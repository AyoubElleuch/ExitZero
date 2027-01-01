from solution import min_cost_max_flow


def test_classic_network():
    edges = [
        (0, 1, 2, 2),
        (0, 2, 2, 5),
        (1, 2, 1, 1),
        (1, 3, 1, 7),
        (2, 3, 3, 1),
    ]
    assert min_cost_max_flow(4, edges, 0, 3) == (4, 25)


def test_parallel_and_zero_cap_edges():
    edges = [
        (0, 1, 3, 10),
        (0, 1, 2, 1),
        (0, 1, 0, -5),
        (1, 2, 4, 2),
    ]
    assert min_cost_max_flow(3, edges, 0, 2) == (4, 30)


def test_negative_cost_edges():
    edges = [
        (0, 1, 2, -3),
        (1, 2, 2, 1),
        (0, 2, 2, 5),
    ]
    assert min_cost_max_flow(3, edges, 0, 2) == (4, 6)


def test_bipartite_min_cost_matching():
    # 3 workers (1..3), 3 jobs (4..6), src=0, snk=7
    cost_mat = [[9, 2, 7], [6, 4, 3], [5, 8, 1]]
    edges = []
    for i in range(3):
        edges.append((0, 1 + i, 1, 0))
        edges.append((4 + i, 7, 1, 0))
        for j in range(3):
            edges.append((1 + i, 4 + j, 1, cost_mat[i][j]))
    assert min_cost_max_flow(8, edges, 0, 7) == (3, 9)  # 2 + 6 + 1 = 9
    # A greedy first assignment 1->3 must be undone to avoid the cost-100 edge.
    reroute = [
        (0, 1, 1, 0), (0, 2, 1, 0), (3, 5, 1, 0), (4, 5, 1, 0),
        (1, 3, 1, 0), (1, 4, 1, 2), (2, 3, 1, 1), (2, 4, 1, 100),
    ]
    assert min_cost_max_flow(6, reroute, 0, 5) == (2, 3)
