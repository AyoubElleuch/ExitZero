from solution import tarjan_scc, solve_2sat


def test_tarjan_scc_basic():
    edges = [(0, 1), (1, 2), (2, 0), (2, 3), (3, 4), (4, 3)]
    sccs = tarjan_scc(5, edges)
    assert sccs == [[3, 4], [0, 1, 2]]


def test_tarjan_deep_iterative():
    n = 3000
    edges = [(i, i + 1) for i in range(n - 1)] + [(n - 1, 0)]
    sccs = tarjan_scc(n, edges)
    assert len(sccs) == 1
    assert len(sccs[0]) == n
    # Without the closing edge every vertex becomes its own component.
    chain = [(i, i + 1) for i in range(4999)]
    assert tarjan_scc(5000, chain) == [[i] for i in reversed(range(5000))]


def test_2sat_satisfiable():
    clauses = [(1, 2), (-1, 3), (-2, -3), (3, 4), (-4, 1)]
    m = solve_2sat(4, clauses)
    assert m is not None
    for a, b in clauses:
        va = m[abs(a)] if a > 0 else not m[abs(a)]
        vb = m[abs(b)] if b > 0 else not m[abs(b)]
        assert va or vb


def test_2sat_unsatisfiable():
    clauses = [(1, 2), (-1, 2), (1, -2), (-1, -2)]
    assert solve_2sat(2, clauses) is None
