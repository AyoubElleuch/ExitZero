import random
from collections import deque
from solution import LinkCutTree


def test_link_cut_and_connectivity():
    lct = LinkCutTree([1, 2, 3, 4])
    assert lct.link(0, 1) is True
    assert lct.link(1, 2) is True
    assert lct.link(0, 2) is False  # would create cycle
    assert lct.connected(0, 2) is True
    assert lct.connected(0, 3) is False
    assert lct.cut(1, 2) is True
    assert lct.connected(0, 2) is False


def test_path_sum_and_updates():
    lct = LinkCutTree([10, 20, 30, 40])
    lct.link(0, 1); lct.link(1, 2); lct.link(2, 3)
    assert lct.path_sum(0, 3) == 100
    lct.update(2, 300)
    assert lct.path_sum(0, 3) == 370
    assert lct.path_sum(1, 1) == 20


def test_rerooting_and_invalid_cut():
    lct = LinkCutTree([1, 2, 3])
    lct.link(0, 1); lct.link(1, 2)
    assert lct.cut(0, 2) is False  # not directly adjacent!
    assert lct.path_sum(2, 0) == 6
    assert lct.cut(0, 1) is True
    assert lct.path_sum(0, 2) is None


def test_dynamic_forest_stress():
    rng = random.Random(17)
    n = 25
    weights = [rng.randint(1, 50) for _ in range(n)]
    lct = LinkCutTree(weights.copy())
    adj: list[set[int]] = [set() for _ in range(n)]

    def bfs_sum(u: int, v: int):
        q = deque([(u, weights[u])])
        seen = {u}
        while q:
            cur, s = q.popleft()
            if cur == v:
                return s
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    q.append((nxt, s + weights[nxt]))
        return None

    for _ in range(800):
        u, v = rng.randrange(n), rng.randrange(n)
        if u == v:
            continue
        op = rng.random()
        if op < 0.45:
            exp = bfs_sum(u, v) is None
            assert lct.link(u, v) == exp
            if exp:
                adj[u].add(v); adj[v].add(u)
        elif op < 0.7:
            exp = v in adj[u]
            assert lct.cut(u, v) == exp
            if exp:
                adj[u].discard(v); adj[v].discard(u)
        elif op < 0.85:
            w = rng.randint(-50, 50)
            weights[u] = w
            lct.update(u, w)
        else:
            assert lct.path_sum(u, v) == bfs_sum(u, v)
    # Check the whole final forest, including both directions and isolated nodes.
    for u in range(n):
        for v in range(n):
            expected = bfs_sum(u, v)
            assert lct.connected(u, v) == (expected is not None)
            assert lct.path_sum(u, v) == expected
