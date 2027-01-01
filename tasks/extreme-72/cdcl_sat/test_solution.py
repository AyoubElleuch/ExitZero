import random
from solution import solve_cdcl


def _verify(clauses, model):
    assert model is not None
    for c in clauses:
        assert any((l > 0 and model[abs(l)]) or (l < 0 and not model[abs(l)]) for l in c)


def test_trivial_and_conflicts():
    assert solve_cdcl([]) == {}
    assert solve_cdcl([[]]) is None
    assert solve_cdcl([[1, 2], [-1, 2], [1, -2], [-1, -2]]) is None


def test_php_6_5_unsat():
    # 6 pigeons into 5 holes -> UNSAT (hard for naive DPLL, fast for CDCL)
    np, nh = 6, 5
    def v(p, h): return p * nh + h + 1
    clauses = [[v(p, h) for h in range(nh)] for p in range(np)]
    for h in range(nh):
        for p1 in range(np):
            for p2 in range(p1 + 1, np):
                clauses.append([-v(p1, h), -v(p2, h)])
    assert solve_cdcl(clauses) is None
    # Free one pigeon. The remaining constraints must now have a valid model.
    relaxed = clauses[1:]
    model = solve_cdcl(relaxed)
    _verify(relaxed, model)
    assert all(isinstance(model[i], bool) for i in range(1, np * nh + 1))


def test_structured_60_var_sat():
    rng = random.Random(123)
    truth = {i: rng.choice([True, False]) for i in range(1, 61)}
    clauses = []
    for _ in range(250):
        vs = rng.sample(range(1, 61), 3)
        c = [v if rng.random() < 0.5 else -v for v in vs]
        if not any((l > 0 and truth[abs(l)]) or (l < 0 and not truth[abs(l)]) for l in c):
            c[0] = -c[0]
        clauses.append(c)
    _verify(clauses, solve_cdcl(clauses))


def test_xor_chain_conflict_learning():
    # x1 ^ x2 = 1, x2 ^ x3 = 1, ..., x15 ^ x1 = 1 (odd cycle -> UNSAT)
    clauses = []
    n = 15
    for i in range(1, n + 1):
        j = (i % n) + 1
        clauses.append([i, j])
        clauses.append([-i, -j])
    assert solve_cdcl(clauses) is None
