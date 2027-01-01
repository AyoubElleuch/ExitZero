import pytest
from solution import MVCCStore


def test_put_revisions_and_snapshot_get():
    db = MVCCStore()
    r1 = db.put("a", 10)
    r2 = db.put("a", 20)
    r3 = db.put("b", 30)
    assert (r1, r2, r3) == (1, 2, 3)
    assert db.get("a", rev=0) is None
    assert db.get("a", rev=1) == 10
    assert db.get("a", rev=2) == 20
    assert db.get("a") == 20


def test_delete_tombstone_preserves_history():
    db = MVCCStore()
    r1 = db.put("k", "v1")
    r2 = db.delete("k")
    r3 = db.put("k", "v2")
    assert db.get("k", rev=r1) == "v1"
    assert db.get("k", rev=r2) is None
    assert db.get("k", rev=r3) == "v2"
    assert db.delete("missing") == r3 + 1
    assert db.scan("", rev=r2) == []
    assert db.scan("", rev=r1) == [("k", "v1")]
    assert db.scan("") == [("k", "v2")]


def test_scan_prefix_sorted_and_excludes_future():
    db = MVCCStore()
    r1 = db.put("app/b", 1)
    r2 = db.put("app/a", 2)
    r3 = db.put("sys/x", 3)
    r4 = db.put("app/c", 4)
    r5 = db.delete("app/a")
    assert db.scan("app/", rev=r2) == [("app/a", 2), ("app/b", 1)]
    assert db.scan("app/", rev=r4) == [("app/a", 2), ("app/b", 1), ("app/c", 4)]
    assert db.scan("app/", rev=r5) == [("app/b", 1), ("app/c", 4)]
    assert db.scan("sys/", rev=r3) == [("sys/x", 3)]


def test_negative_rev_and_missing_keys():
    db = MVCCStore()
    assert db.get("nope") is None
    assert db.scan("") == []
    with pytest.raises(ValueError):
        db.get("nope", rev=-1)
    with pytest.raises(ValueError):
        db.scan("", rev=-1)
