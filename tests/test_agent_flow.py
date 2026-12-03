"""M4 without the API: a fake client drives the real tools like the model would.

This tests the plumbing: tools, submit/validate loop, approval, revision,
reservations, documents and the decision log. The real model is tested by
tests/test_agent_scenarios.py (pytest -m agent).
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.console import Console

from medaccess.agent.runner import AgentError, propose
from medaccess.cli.approval import Decision
from medaccess.cli.run import run_scenario
from medaccess.config import load_config
from medaccess.core.forecast import ranked_shortages
from medaccess.scenario import load_world

from test_scenarios import REFERENCE

ROOT = Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT)


class FakeClient:
    """Stands in for anthropic.Anthropic(): each conversation follows a script.

    A script is a list of (tool_name, input) calls; "{proposal}" is replaced by
    the next proposal from `proposals`.
    """

    def __init__(self, proposals, script=None):
        self.proposals = list(proposals)
        self.script = script
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(tool_runner=self._tool_runner))

    def _tool_runner(self, **kwargs):
        self.requests.append(kwargs)
        tools = {t.name: t for t in kwargs["tools"]}
        results = []

        def until_done():
            proposal = self.proposals.pop(0)
            steps = self.script or [
                ("find_donors", {"medicine": proposal["medicine"], "recipient": proposal["recipient"]}),
                ("submit_proposal", {"proposal": proposal}),
            ]
            for name, args in steps:
                results.append((name, json.loads(tools[name].call(args))))
            return SimpleNamespace(stop_reason="end_turn")

        self.results = results
        return SimpleNamespace(until_done=until_done)


def reference(name):
    _, _, scenario = load_world(CONFIG, name)
    return {"recipient": scenario.target_facility, "medicine": scenario.target_medicine, "rationale": "reference",
            **{k: (v if k == "type" else [t.model_dump() for t in v] if k == "transfers" else v.model_dump())
               for k, v in REFERENCE[name].items()}}


def scripted(*decisions):
    queue = list(decisions)
    return lambda console: queue.pop(0)


def quiet():
    """A console that records instead of printing."""
    return Console(record=True, width=120, file=open(__import__("os").devnull, "w", encoding="utf-8"))


@pytest.mark.parametrize("name", ["baseline", "river-cutoff", "oxytocin-cutoff", "vehicle-cancelled", "short-dated"])
def test_propose_returns_the_checked_proposal(name):
    district, config, _ = load_world(CONFIG, name)
    (shortage,) = ranked_shortages(district, config)
    client = FakeClient([reference(name)])
    steps = []
    result = propose(client, district, config, shortage, on_step=steps.append)
    assert result.check.valid
    assert result.proposal.type == REFERENCE[name]["type"]
    assert steps[-1] == "proposal ready"
    request = client.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["output_config"] == {"effort": "high"}
    assert {t.name for t in request["tools"]} == {
        "project_stock", "find_donors", "list_transport_options", "check_plan", "submit_proposal"}


def test_an_invalid_submission_is_sent_back_with_errors():
    district, config, _ = load_world(CONFIG, "baseline")
    (shortage,) = ranked_shortages(district, config)
    bad = reference("baseline")
    bad["transfers"][0]["tier"] = "borrowing"
    good = reference("baseline")
    client = FakeClient([good], script=[("submit_proposal", {"proposal": bad}), ("submit_proposal", {"proposal": good})])
    result = propose(client, district, config, shortage)
    first, second = client.results
    assert first[1]["accepted"] is False and any("should be marked 'surplus'" in e for e in first[1]["errors"])
    assert second[1]["accepted"] is True
    assert result.proposal.transfers[0].tier == "surplus"


def test_no_submission_is_an_error():
    district, config, _ = load_world(CONFIG, "baseline")
    (shortage,) = ranked_shortages(district, config)
    client = FakeClient([reference("baseline")], script=[("find_donors", {"medicine": "amlo", "recipient": "mine_road"})])
    with pytest.raises(AgentError):
        propose(client, district, config, shortage)


def test_tools_report_impossible_options_with_reasons():
    district, config, _ = load_world(CONFIG, "oxytocin-cutoff")
    (shortage,) = ranked_shortages(district, config)
    client = FakeClient(
        [reference("oxytocin-cutoff")],
        script=[
            ("list_transport_options", {"donor": "store", "recipient": "river_crossing", "medicine": "oxy", "quantity": 5}),
            ("submit_proposal", {"proposal": reference("oxytocin-cutoff")}),
        ],
    )
    propose(client, district, config, shortage)
    options = client.results[0][1]["options"]
    assert all(not o["possible"] for o in options)
    assert any("seasonal track closed" in o["reason"] for o in options)


def test_approve_writes_documents_logs_and_reserves(tmp_path):
    district, config, _ = load_world(CONFIG, "vehicle-cancelled")
    outcome = run_scenario(district, config, "vehicle-cancelled", FakeClient([reference("vehicle-cancelled")]),
                           quiet(), scripted(Decision("approve")), tmp_path)
    (entry,) = outcome.decisions
    assert entry["decision"] == "approved"
    docs = sorted(p.name for p in (outcome.run_dir / "documents").iterdir())
    assert any("voucher-store" in d for d in docs)
    assert any("natpharm-emergency-order" in d for d in docs)
    assert any("provincial-notice" in d for d in docs)
    assert len((outcome.run_dir / "decisions.jsonl").read_text().splitlines()) == 1
    assert {(r.donor_id, r.quantity) for r in district.reservations} == {("store", 30), ("mine_road", 31)}


def test_revise_sends_the_instruction_and_then_approves(tmp_path):
    district, config, _ = load_world(CONFIG, "baseline")
    client = FakeClient([reference("baseline"), reference("baseline")])
    outcome = run_scenario(district, config, "baseline", client, quiet(),
                           scripted(Decision("revise", "don't use Market Clinic"), Decision("approve")), tmp_path)
    assert [d["decision"] for d in outcome.decisions] == ["revised", "approved"]
    revision_prompt = client.requests[1]["messages"][0]["content"]
    assert "don't use Market Clinic" in revision_prompt
    assert "Previous proposal" in revision_prompt


def test_reject_logs_the_reason_and_writes_no_documents(tmp_path):
    district, config, _ = load_world(CONFIG, "baseline")
    outcome = run_scenario(district, config, "baseline", FakeClient([reference("baseline")]), quiet(),
                           scripted(Decision("reject", "Market is closed this week")), tmp_path)
    (entry,) = outcome.decisions
    assert entry["decision"] == "rejected" and entry["reason"] == "Market is closed this week"
    assert not (outcome.run_dir / "documents").exists()
    assert district.reservations == []


# --- API failures become plain messages ------------------------------------

import anthropic
import httpx2 as httpx  # the HTTP library this SDK version uses


def api_error(cls, status, message="error"):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx.Response(status, request=request), body=None)


class FailingClient(FakeClient):
    """Raises `errors` in order on until_done(), then behaves like FakeClient."""

    def __init__(self, errors, proposals):
        super().__init__(proposals)
        self.errors = list(errors)

    def _tool_runner(self, **kwargs):
        runner = super()._tool_runner(**kwargs)
        if self.errors:
            error = self.errors.pop(0)

            def fail():
                raise error

            return SimpleNamespace(until_done=fail)
        return runner


def baseline_shortage():
    district, config, _ = load_world(CONFIG, "baseline")
    (shortage,) = ranked_shortages(district, config)
    return district, config, shortage


def test_bad_key_is_a_plain_message():
    district, config, shortage = baseline_shortage()
    client = FailingClient([api_error(anthropic.AuthenticationError, 401)], [])
    with pytest.raises(AgentError, match="API key was rejected"):
        propose(client, district, config, shortage)


def test_no_network_points_to_replay():
    district, config, shortage = baseline_shortage()
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    with pytest.raises(AgentError, match="medaccess replay"):
        propose(FailingClient([error], []), district, config, shortage)


def test_rejected_fallback_beta_retries_without_it():
    district, config, shortage = baseline_shortage()
    rejected = api_error(anthropic.BadRequestError, 400, "fallbacks: unknown beta")
    client = FailingClient([rejected], [reference("baseline")])
    result = propose(client, district, config, shortage)
    assert result.check.valid
    assert "fallbacks" in client.requests[0] and "fallbacks" not in client.requests[1]
