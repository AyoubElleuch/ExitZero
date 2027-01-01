import pytest
from solution import infer_type


def test_identity_and_higher_order():
    assert infer_type("fun x -> x") == "'a -> 'a"
    assert infer_type("fun f -> fun g -> fun x -> f (g x)") == "('a -> 'b) -> ('c -> 'a) -> 'c -> 'b"


def test_let_polymorphism():
    assert infer_type("let id = fun x -> x in (id 1, id true)") == "(int, bool)"
    assert infer_type("let k = fun x -> fun y -> x in (k 1 true, k false 2)") == "(int, bool)"
    # A let-bound function may generalize its argument but not a captured type.
    assert infer_type("fun x -> let f = fun y -> (x, y) in (f 1, f true)") == (
        "'a -> (('a, int), ('a, bool))"
    )
    with pytest.raises(ValueError):
        infer_type("fun f -> let g = fun x -> f x in (g 1, g true)")


def test_conditionals_and_pairs():
    assert infer_type("fun b -> if b then 1 else 2") == "bool -> int"
    assert infer_type("fun x -> (x, x)") == "'a -> ('a, 'a)"


def test_occurs_check_and_type_errors():
    with pytest.raises(ValueError):
        infer_type("fun x -> x x")  # infinite type!
    with pytest.raises(ValueError):
        infer_type("if 1 then 2 else 3")
    with pytest.raises(ValueError):
        infer_type("(fun f -> (f 1, f true)) (fun x -> x)")  # monomorphic param!
