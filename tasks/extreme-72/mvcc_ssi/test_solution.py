from solution import SSIDB


def test_snapshot_isolation_reads():
    db = SSIDB()
    t0 = db.begin()
    db.write(t0, "x", 10)
    assert db.commit(t0) is True
    t1 = db.begin()
    t2 = db.begin()
    db.write(t2, "x", 20)
    assert db.commit(t2) is True
    assert db.read(t1, "x") == 10  # snapshot before t2 committed
    assert db.commit(t1) is True


def test_write_write_conflict():
    db = SSIDB()
    t1 = db.begin()
    t2 = db.begin()
    db.write(t1, "k", 1)
    db.write(t2, "k", 2)
    assert db.commit(t1) is True
    assert db.commit(t2) is False
    # A conflict on one key must roll back the transaction's other writes.
    a, b = db.begin(), db.begin()
    db.write(a, "k", 3)
    db.write(b, "k", 4)
    db.write(b, "audit", 99)
    assert db.read(b, "audit") == 99
    assert db.commit(a) is True
    assert db.commit(b) is False
    reader = db.begin()
    assert db.read(reader, "k") == 3
    assert db.read(reader, "audit") is None
    assert db.commit(reader) is True


def test_write_skew_aborted_by_ssi():
    db = SSIDB()
    t0 = db.begin()
    db.write(t0, "a", 100)
    db.write(t0, "b", 100)
    assert db.commit(t0) is True

    t1 = db.begin()
    t2 = db.begin()
    assert db.read(t1, "a") == 100 and db.read(t1, "b") == 100
    assert db.read(t2, "a") == 100 and db.read(t2, "b") == 100
    db.write(t1, "a", 0)
    db.write(t2, "b", 0)
    assert db.commit(t1) is True
    assert db.commit(t2) is False  # write skew detected!


def test_three_tx_cycle_and_safe_concurrency():
    db = SSIDB()
    t0 = db.begin()
    for k in ("x", "y", "z"):
        db.write(t0, k, 0)
    assert db.commit(t0) is True
    # Safe disjoint concurrent writes
    s1, s2 = db.begin(), db.begin()
    db.read(s1, "x"); db.write(s1, "x", 1)
    db.read(s2, "y"); db.write(s2, "y", 2)
    assert db.commit(s1) is True
    assert db.commit(s2) is True
    # 3-way rw cycle: T1(r x, w y), T2(r y, w z), T3(r z, w x)
    c1, c2, c3 = db.begin(), db.begin(), db.begin()
    db.read(c1, "x"); db.write(c1, "y", 10)
    db.read(c2, "y"); db.write(c2, "z", 20)
    db.read(c3, "z"); db.write(c3, "x", 30)
    assert db.commit(c1) is True
    assert db.commit(c2) is True
    assert db.commit(c3) is False
