from solution import PersistentMap


def test_immutability_across_branches():
    v0 = PersistentMap()
    v1 = v0.set(10, "a").set(20, "b")
    b1 = v1.set(30, "c1").set(10, "a1")
    b2 = v1.set(30, "c2").set(5, "z")
    assert len(v0) == 0
    assert v1.items() == [(10, "a"), (20, "b")]
    assert b1.items() == [(10, "a1"), (20, "b"), (30, "c1")]
    assert b2.items() == [(5, "z"), (10, "a"), (20, "b"), (30, "c2")]


def test_delete_preserves_old_versions():
    v = PersistentMap()
    for i in range(1, 21):
        v = v.set(i, i * 10)
    v_del = v
    for i in range(1, 21, 2):
        v_del = v_del.delete(i)
    assert len(v) == 20
    assert len(v_del) == 10
    assert v.get(5) == 50
    assert v_del.get(5) is None
    assert v_del.get(6) == 60


def test_overwrite_and_sorted_items():
    v = PersistentMap().set(3, "c").set(1, "a").set(2, "b").set(2, "B")
    assert len(v) == 3
    assert v.items() == [(1, "a"), (2, "B"), (3, "c")]
    assert v.delete(999).items() == [(1, "a"), (2, "B"), (3, "c")]


def test_structural_sharing_speed_2500():
    versions = [PersistentMap()]
    cur = versions[0]
    for i in range(2500):
        cur = cur.set((i * 37) % 1000, i)
        versions.append(cur)
    assert len(versions[0]) == 0
    assert len(versions[100]) == 100
    assert versions[100].get(0) == 0
    assert versions[-1].get(0) == 2000
    # Fork intermediate versions and retain every deletion snapshot.
    branches = [versions[1000]]
    for k in range(0, 1000, 2):
        branches.append(branches[-1].delete(k))
    original = dict(versions[1000].items())
    assert len(original) == 1000
    for i in (0, 1, 127, 499, 500):
        assert branches[i].items() == sorted(
            (k, v) for k, v in original.items() if k % 2 or k >= 2 * i
        )
    assert len(versions[-1]) == 1000
