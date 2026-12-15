"""M5: record a run, then replay it with no API key."""

import json
import os
from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

from medaccess.cli.approval import Decision
from medaccess.cli.main import app
from medaccess.cli.run import run_scenario
from medaccess.config import load_config
from medaccess.recording import Recorder, load_recording, replay
from medaccess.scenario import load_world

from test_agent_flow import FakeClient, reference

ROOT = Path(__file__).resolve().parents[1]


def silent_recording_console():
    return Console(record=True, width=110, file=open(os.devnull, "w", encoding="utf-8"))


def record(tmp_path, name="river-cutoff", decisions=(Decision("approve"),)) -> Path:
    district, config, _ = load_world(load_config(ROOT), name)
    console = silent_recording_console()
    recorder = Recorder(console, name, config.agent.model, config.agent.effort)
    queue = list(decisions)
    proposals = [reference(name) for _ in decisions]
    run_scenario(district, config, name, FakeClient(proposals), console, lambda c: queue.pop(0),
                 tmp_path / "runs", on_event=recorder.on_event)
    path = tmp_path / f"{name}.json"
    recorder.save(path)
    return path


def test_recording_has_the_run_in_order(tmp_path):
    payload = load_recording(record(tmp_path))
    kinds = [e["kind"] for e in payload["events"]]
    assert kinds[0] == "start" and kinds[-1] == "end"
    assert kinds.index("proposal") < kinds.index("decision")
    assert "step" in kinds
    proposal = next(e for e in payload["events"] if e["kind"] == "proposal")["data"]["proposal"]
    assert proposal["recipient"] == "river_crossing"
    assert "Stock status" in payload["events"][0]["screen"]


def test_recording_holds_no_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-" + "ant-" + "test-fake-value")  # built from parts: no key-shaped text in the repo
    text = record(tmp_path).read_text(encoding="utf-8")
    assert "sk-ant" not in text
    assert "x-api-key" not in text.lower()
    assert "authorization" not in text.lower()


def test_replay_shows_the_same_screens_without_the_api(tmp_path, monkeypatch):
    path = record(tmp_path, decisions=(Decision("revise", "use the vehicle"), Decision("approve")))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    console = silent_recording_console()
    pauses = []
    replay(path, console, wait=pauses.append, step_delay=0)
    out = console.export_text()
    assert "REPLAY" in out
    assert "Transfer plan" in out
    assert "asked for a revision: use the vehicle (recorded)" in out
    assert "approved (recorded)" in out
    assert "Run summary" in out
    assert len(pauses) == 1 + 2  # before the agent starts, and before each decision


def test_cli_replay_with_no_key(tmp_path, monkeypatch):
    path = record(tmp_path, name="oxytocin-cutoff")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = CliRunner().invoke(app, ["replay", str(path), "--no-pause"])
    assert result.exit_code == 0, result.output
    assert "Escalation beyond the district" in result.output


def test_cli_replay_rejects_other_files(tmp_path):
    bogus = tmp_path / "x.json"
    bogus.write_text(json.dumps({"hello": 1}))
    result = CliRunner().invoke(app, ["replay", str(bogus), "--no-pause"])
    assert result.exit_code == 1


def test_cli_scripted_recording_then_replay(tmp_path, monkeypatch):
    import medaccess.agent.runner as runner_module

    monkeypatch.setattr(runner_module, "make_client", lambda: FakeClient([reference("baseline")]))
    monkeypatch.chdir(ROOT)
    path = tmp_path / "baseline.json"
    result = CliRunner().invoke(app, ["run", "--scenario", "baseline", "--auto-approve", "--record", str(path),
                                       "--runs-dir", str(tmp_path / "runs")])
    assert result.exit_code == 0, result.output
    payload = load_recording(path)
    decision = next(e for e in payload["events"] if e["kind"] == "decision")["data"]
    assert decision == {"action": "approve", "text": "auto-approved (scripted run)"}
    replayed = CliRunner().invoke(app, ["replay", str(path), "--no-pause"])
    assert replayed.exit_code == 0 and "approved: auto-approved (scripted run) (recorded)" in replayed.output


def test_shipped_recordings_hold_no_home_paths():
    import re

    # built from parts, so privacy scanners don't read the pattern itself as a home path
    users, home_dir = "Users", "home"
    # A drive path to the users folder, written plainly (one backslash) or JSON-escaped (two).
    home = re.compile(r"[A-Za-z]:\\{1,2}" + users + r"\\{1,2}|/" + users + "/|/" + home_dir + "/")
    for path in sorted((ROOT / "recordings").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert not home.search(text), f"{path.name} contains a home-folder path"
