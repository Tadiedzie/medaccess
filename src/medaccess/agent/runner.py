"""One agent conversation per projected stock-out, using the SDK's Tool Runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from ..config import Config
from ..core.forecast import Projection
from ..core.plan_check import PlanCheck
from ..model import District
from ..proposal import Proposal
from .prompt import revision_message, system_prompt, task_message
from .tools import RunContext, build_tools

MAX_ITERATIONS = 25


class AgentError(RuntimeError):
    """The conversation ended without a valid Proposal."""


@dataclass
class AgentResult:
    proposal: Proposal
    check: PlanCheck
    tool_calls: list[dict]


def make_client() -> Any:
    import logging

    import anthropic

    # The Tool Runner logs a traceback when a tool call fails (for example a
    # malformed Proposal). The error already goes back to the model as a tool
    # result, so keep the traceback off the presentation screen.
    logging.getLogger("anthropic").addHandler(logging.NullHandler())
    logging.getLogger("anthropic").propagate = False
    return anthropic.Anthropic()


# If a safety classifier declines, the server retries on a fallback model.
FALLBACK_PARAMS = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


def _api_error_message(exc: Exception) -> str | None:
    """A plain message for an API failure, or None if it isn't one."""
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return None
    if isinstance(exc, anthropic.AuthenticationError):
        return "the API key was rejected; check ANTHROPIC_API_KEY (or watch a recording with `medaccess replay`)"
    if isinstance(exc, anthropic.PermissionDeniedError):
        return f"this API key can't use {exc.body!r}; check the model in config.toml"
    if isinstance(exc, anthropic.NotFoundError):
        return "the model wasn't found; check `model` in config.toml or pass --model"
    if isinstance(exc, anthropic.RateLimitError):
        return "rate limited by the API; wait a minute and run again"
    if isinstance(exc, anthropic.APIConnectionError):
        return "couldn't reach the API (no network?); watch a recording with `medaccess replay` instead"
    if isinstance(exc, anthropic.APIStatusError):
        return f"the API returned an error ({exc.status_code}): {exc.message}"
    return None


def propose(
    client: Any,
    district: District,
    config: Config,
    shortage: Projection,
    on_step: Callable[[str], None] = lambda line: None,
    revision: tuple[Proposal, str] | None = None,
) -> AgentResult:
    """Ask the agent for a Proposal for one shortage (optionally revising a previous one)."""
    content = task_message(district, config, shortage)
    if revision is not None:
        previous, instruction = revision
        content += "\n\n" + revision_message(previous.model_dump_json(), instruction)

    def attempt(extra: dict) -> tuple[RunContext, Any]:
        ctx = RunContext(district, config, shortage.facility_id, shortage.medicine_id, on_step=on_step)
        runner = client.beta.messages.tool_runner(
            model=config.agent.model,
            max_tokens=config.agent.max_tokens,
            system=system_prompt(district, config),
            tools=build_tools(ctx),
            messages=[{"role": "user", "content": content}],
            output_config={"effort": config.agent.effort},
            max_iterations=MAX_ITERATIONS,
            **extra,
        )
        return ctx, runner.until_done()

    try:
        try:
            ctx, final = attempt(FALLBACK_PARAMS)
        except Exception as exc:
            # An account that doesn't accept the fallback beta: retry once without it.
            if getattr(exc, "status_code", None) == 400 and "fallback" in str(exc).lower():
                ctx, final = attempt({})
            else:
                raise
    except Exception as exc:
        message = _api_error_message(exc)
        if message is None:
            raise
        raise AgentError(message) from exc

    if ctx.submitted is None or ctx.submitted_check is None:
        reason = getattr(final, "stop_reason", "unknown")
        if reason == "refusal":
            raise AgentError("the model declined this request (refusal); try again or use replay")
        raise AgentError(f"the agent finished without a valid proposal (stop reason: {reason})")
    return AgentResult(ctx.submitted, ctx.submitted_check, ctx.tool_calls)
