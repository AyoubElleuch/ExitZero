import pytest
from solution import StateMachine


def test_specific_beats_wildcard():
    sm = StateMachine(
        "idle",
        {
            ("idle", "start"): "running",
            ("idle", "*"): "error",
            ("*", "reset"): "idle",
        },
    )
    assert sm.step("start") == "running"
    assert sm.step("reset") == "idle"
    assert sm.step("unknown") == "error"


def test_invalid_raise_vs_ignore():
    sm_raise = StateMachine("a", {("a", "go"): "b"}, on_invalid="raise")
    with pytest.raises(ValueError):
        sm_raise.step("nope")

    sm_ign = StateMachine("a", {("a", "go"): "b"}, on_invalid="ignore")
    assert sm_ign.step("nope") == "a"
    assert sm_ign.state == "a"


def test_run_trace_and_state_property():
    sm = StateMachine("s0", {("s0", "e1"): "s1", ("s1", "e2"): "s2"})
    assert sm.run(["e1", "e2"]) == ["s0", "s1", "s2"]
    assert sm.state == "s2"


def test_wildcard_precedence_and_bad_mode():
    sm = StateMachine(
        "s0",
        {("s0", "*"): "from_state_wild", ("*", "ev"): "from_ev_wild", ("*", "*"): "fallback"},
    )
    assert sm.step("ev") == "from_state_wild"
    with pytest.raises(ValueError):
        StateMachine("a", {}, on_invalid="silent")
    assert sm.step("ev") == "from_ev_wild"
    assert sm.run(["unknown"]) == ["from_ev_wild", "fallback"]
    assert sm.run([]) == ["fallback"]
