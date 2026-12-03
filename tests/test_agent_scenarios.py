"""The real model on all 8 reference scenarios. Costs money; needs credentials.

    pytest -m agent

Checks structure, never wording: the Proposal type, recipient and medicine,
the transport modes, the plan checker, and scenario-specific expectations
(Borrowing, short-dated stock).
"""

import os
from pathlib import Path

import pytest

from medaccess.agent.runner import make_client, propose
from medaccess.config import load_config
from medaccess.core.forecast import ranked_shortages
from medaccess.scenario import list_scenarios, load_world

ROOT = Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT)

pytestmark = [
    pytest.mark.agent,
    pytest.mark.skipif(
        not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")),
        reason="needs ANTHROPIC_API_KEY (real API calls)",
    ),
]


@pytest.fixture(scope="module")
def client():
    return make_client()


@pytest.mark.parametrize("name", [s.name for s in list_scenarios(CONFIG)])
def test_agent_proposes_the_expected_outcome(client, name):
    district, config, scenario = load_world(CONFIG, name)
    (shortage,) = ranked_shortages(district, config)
    steps = []
    result = propose(client, district, config, shortage, on_step=steps.append)
    p = result.proposal

    assert result.check.valid, result.check.errors
    assert (p.recipient, p.medicine) == (scenario.target_facility, scenario.target_medicine)
    assert p.type == scenario.expected, f"{p.type}: {p.rationale}"
    modes = {t.transport_option_id.split(":")[0] for t in p.transfers}
    assert modes <= set(scenario.expected_modes), modes
    if scenario.raw.get("expected_tier") == "borrowing":
        assert any(t.tier == "borrowing" for t in p.transfers)
    if scenario.raw.get("expected_short_dated"):
        assert any(t.uses_short_dated for t in p.transfers)
    if p.escalation:
        assert p.escalation.options_ruled_out
    assert "submitting the proposal" in steps
