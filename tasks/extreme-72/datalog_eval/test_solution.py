import pytest
from solution import eval_datalog


def test_transitive_closure():
    facts = [("edge", ("a", "b")), ("edge", ("b", "c")), ("edge", ("c", "a"))]
    rules = [
        (("reach", ("X", "Y")), [(True, "edge", ("X", "Y"))]),
        (("reach", ("X", "Z")), [(True, "reach", ("X", "Y")), (True, "edge", ("Y", "Z"))]),
    ]
    db = eval_datalog(facts, rules)
    assert len(db["reach"]) == 9


def test_stratified_negation_unreachable():
    facts = [
        ("node", ("a",)), ("node", ("b",)), ("node", ("c",)), ("node", ("d",)),
        ("edge", ("a", "b")), ("edge", ("b", "c")),
    ]
    rules = [
        (("reach", ("a",)), []),
        (("reach", ("Y",)), [(True, "reach", ("X",)), (True, "edge", ("X", "Y"))]),
        (("unreach", ("X",)), [(True, "node", ("X",)), (False, "reach", ("X",))]),
    ]
    db = eval_datalog(facts, rules)
    assert db["unreach"] == {("d",)}
    # Put the negative rule first. It must still wait for the recursive fixpoint.
    facts.extend([("edge", ("c", "e")), ("node", ("e",)), ("edge", ("e", "b"))])
    db = eval_datalog(facts, list(reversed(rules)))
    assert db["reach"] == {("a",), ("b",), ("c",), ("e",)}
    assert db["unreach"] == {("d",)}


def test_multi_stratum_pipeline():
    facts = [("v", (1,)), ("v", (2,)), ("v", (3,)), ("bad", (2,))]
    rules = [
        (("good", ("X",)), [(True, "v", ("X",)), (False, "bad", ("X",))]),
        (("not_good", ("X",)), [(True, "v", ("X",)), (False, "good", ("X",))]),
    ]
    db = eval_datalog(facts, rules)
    assert db["good"] == {(1,), (3,)}
    assert db["not_good"] == {(2,)}


def test_negative_cycle_rejected():
    facts = [("v", (1,))]
    rules = [
        (("p", ("X",)), [(True, "v", ("X",)), (False, "q", ("X",))]),
        (("q", ("X",)), [(True, "v", ("X",)), (False, "p", ("X",))]),
    ]
    with pytest.raises(ValueError):
        eval_datalog(facts, rules)
