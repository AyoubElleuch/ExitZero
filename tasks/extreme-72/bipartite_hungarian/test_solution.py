import random
from itertools import permutations
from solution import hungarian


def test_square_and_negative_costs():
    m = [[9, 2, 7, 8], [6, 4, 3, 7], [5, 8, 1, 8], [7, 6, 9, 4]]
    cost, pairs = hungarian(m)
    assert cost == 13.0
    assert len(pairs) == 4
    m2 = [[-5, -1], [-10, -2]]
    c2, _ = hungarian(m2)
    assert c2 == -11.0


def test_rectangular_matrices():
    m = [[10, 1, 5, 9], [2, 8, 7, 3]]
    cost, pairs = hungarian(m)
    assert cost == 3.0
    assert pairs == [(0, 1), (1, 0)]
    mt = [[10, 2], [1, 8], [5, 7], [9, 3]]
    cost2, pairs2 = hungarian(mt)
    assert cost2 == 3.0
    assert pairs2 == [(0, 1), (1, 0)]
    rng = random.Random(117)
    for height, width in [(3, 6), (5, 4), (4, 4)]:
        matrix = [[rng.randrange(-5, 6) for _ in range(width)] for _ in range(height)]
        # Enumerate the smaller dimension against distinct choices in the larger.
        wide = matrix if height <= width else list(zip(*matrix))
        optimum = min(sum(row[j] for row, j in zip(wide, cols))
                      for cols in permutations(range(len(wide[0])), len(wide)))
        total, assignment = hungarian(matrix)
        assert total == optimum
        assert assignment == sorted(assignment)
        assert len(assignment) == len({i for i, _ in assignment}) == min(height, width)
        assert len({j for _, j in assignment}) == len(assignment)
        assert all(0 <= i < height and 0 <= j < width for i, j in assignment)
        assert sum(matrix[i][j] for i, j in assignment) == total


def test_empty_and_single():
    assert hungarian([]) == (0.0, [])
    assert hungarian([[42]]) == (42.0, [(0, 0)])


def test_60x60_performance_and_optimality():
    rng = random.Random(55)
    n = 60
    # Construct matrix with known planted optimal assignment on diagonal (cost 1) vs others (10..50)
    m = [[rng.randint(10, 50) for _ in range(n)] for _ in range(n)]
    perm = list(range(n))
    rng.shuffle(perm)
    for i, j in enumerate(perm):
        m[i][j] = 1
    cost, pairs = hungarian(m)
    assert cost == float(n)
    assert pairs == [(i, perm[i]) for i in range(n)]
