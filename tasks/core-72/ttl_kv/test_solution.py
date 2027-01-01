import pytest
from solution import TTLStore


def test_set_get_and_exact_expiry():
    s = TTLStore()
    s.set("k", "v", ttl=5.0, now=10.0)
    assert s.get("k", now=14.999) == "v"
    assert s.get("k", now=15.0) is None
    assert s.get("k", now=15.0, default="gone") == "gone"


def test_ttl_zero_and_none():
    s = TTLStore()
    s.set("ephemeral", 1, ttl=0.0, now=10.0)
    assert s.get("ephemeral", now=10.0) is None
    s.set("forever", 42, ttl=None, now=10.0)
    assert s.get("forever", now=1e9) == 42
    s.set("forever", False, ttl=0.5, now=1e9)
    assert s.get("forever", now=1e9, default=True) is False
    assert s.get("forever", now=1e9 + 0.5, default="expired") == "expired"
    assert s.delete("forever") is False


def test_delete_idempotent_and_overwrite():
    s = TTLStore()
    s.set("a", 1, ttl=5.0, now=0.0)
    s.set("a", 2, ttl=10.0, now=4.0)
    assert s.get("a", now=13.0) == 2
    assert s.delete("a") is True
    assert s.delete("a") is False
    assert s.get("a", now=13.0) is None


def test_keys_sorted_and_invalid_ttl():
    s = TTLStore()
    s.set("b", 1, ttl=5.0, now=0.0)
    s.set("a", 2, ttl=10.0, now=0.0)
    s.set("c", 3, ttl=None, now=0.0)
    assert s.keys(now=5.0) == ["a", "c"]
    with pytest.raises(ValueError):
        s.set("bad", 0, ttl=-1.0, now=0.0)
