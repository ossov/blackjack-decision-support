"""Speaking the advice and listening take a few seconds, so the decision time can be set."""
from sim.server import Sim, parse_args


def test_the_decision_time_is_ten_seconds_unless_set(tmp_path):
    sim = Sim(parse_args(["--seed", "1", "--history", str(tmp_path / "h.jsonl")]))
    assert sim.table.rules.decision_seconds == 10


def test_the_decision_time_can_be_set_for_voice_play(tmp_path):
    sim = Sim(parse_args(["--seed", "1", "--decision-seconds", "25", "--history", str(tmp_path / "h.jsonl")]))
    assert sim.table.rules.decision_seconds == 25 and sim.table.rules.insurance_seconds == 25
