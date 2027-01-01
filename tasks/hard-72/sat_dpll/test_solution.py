from solution import solve_sat


def _check(clauses, model):
    assert model is not None
    for c in clauses:
        assert any((lit > 0 and model[abs(lit)]) or (lit < 0 and not model[abs(lit)]) for lit in c)


def test_basic_sat_and_unsat():
    assert solve_sat([]) == {}
    assert solve_sat([[]]) is None
    assert solve_sat([[1], [-1]]) is None
    c = [[1, 2], [-1, 3], [-2, -3], [1, -2]]
    _check(c, solve_sat(c))
    # Propagation can satisfy a clause before every variable has been bound.
    clauses = [[1], [1, 7], [9, -9], [-3, -3]]
    model = solve_sat(clauses)
    _check(clauses, model)
    assert all(isinstance(model[v], bool) for v in (1, 3, 7, 9))


def test_unit_propagation_chain():
    # 1 -> 2 -> 3 -> ... -> 40, and 1 is True
    clauses = [[1]] + [[-i, i + 1] for i in range(1, 40)]
    m = solve_sat(clauses)
    _check(clauses, m)
    assert all(m[i] is True for i in range(1, 41))
    clauses.append([-40])
    assert solve_sat(clauses) is None


def test_pigeonhole_unsat():
    # 5 pigeons into 4 holes -> UNSAT
    n_pigeons, n_holes = 5, 4
    def var(p, h):
        return p * n_holes + h + 1
    clauses = []
    for p in range(n_pigeons):
        clauses.append([var(p, h) for h in range(n_holes)])
    for h in range(n_holes):
        for p1 in range(n_pigeons):
            for p2 in range(p1 + 1, n_pigeons):
                clauses.append([-var(p1, h), -var(p2, h)])
    assert solve_sat(clauses) is None


def test_graph_coloring_sat():
    # Petersen graph (10 vertices, 15 edges) is 3-colorable
    edges = [
        (0,1),(1,2),(2,3),(3,4),(4,0),
        (5,7),(7,9),(9,6),(6,8),(8,5),
        (0,5),(1,6),(2,7),(3,8),(4,9),
    ]
    def v(node, color):
        return node * 3 + color + 1
    clauses = []
    for node in range(10):
        clauses.append([v(node, 0), v(node, 1), v(node, 2)])
        for c1 in range(3):
            for c2 in range(c1 + 1, 3):
                clauses.append([-v(node, c1), -v(node, c2)])
    for a, b in edges:
        for c in range(3):
            clauses.append([-v(a, c), -v(b, c)])
    _check(clauses, solve_sat(clauses))
