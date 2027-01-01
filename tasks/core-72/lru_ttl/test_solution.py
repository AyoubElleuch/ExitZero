import pytest
from solution import LRUTTLCache


def test_lru_eviction_and_recency_refresh():
    c = LRUTTLCache(capacity=2)
    c.put("a", 1, ttl=None, now=0.0)
    c.put("b", 2, ttl=None, now=1.0)
    assert c.get("a", now=2.0) == 1  # refreshes 'a' to MRU; 'b' is now LRU
    c.put("c", 3, ttl=None, now=3.0)
    assert c.get("b", now=4.0) is None
    assert c.get("a", now=4.0) == 1
    assert c.get("c", now=4.0) == 3


def test_expired_entries_free_capacity():
    c = LRUTTLCache(capacity=2)
    c.put("a", 1, ttl=5.0, now=0.0)
    c.put("b", 2, ttl=20.0, now=1.0)
    # At now=5.0, 'a' is expired so adding 'c' must NOT evict 'b'
    c.put("c", 3, ttl=20.0, now=5.0)
    assert c.size(now=5.0) == 2
    assert c.get("b", now=6.0) == 2
    assert c.get("c", now=6.0) == 3
    assert c.get("a", now=6.0) is None
    # The expired key can be newer than the oldest live key.
    c.put("a", 4, ttl=1, now=7)
    c.put("d", 5, ttl=None, now=8)
    assert c.get("c", now=8) == 3
    assert c.get("d", now=8) == 5


def test_overwrite_moves_to_mru():
    c = LRUTTLCache(capacity=2)
    c.put("a", 1, ttl=None, now=0.0)
    c.put("b", 2, ttl=None, now=1.0)
    c.put("a", 10, ttl=None, now=2.0)  # 'a' becomes MRU, 'b' is LRU
    c.put("c", 3, ttl=None, now=3.0)
    assert c.get("b", now=4.0) is None
    assert c.get("a", now=4.0) == 10
    assert c.get("c", now=4.0) == 3


def test_ttl_zero_and_invalid_args():
    with pytest.raises(ValueError):
        LRUTTLCache(capacity=0)
    c = LRUTTLCache(capacity=2)
    with pytest.raises(ValueError):
        c.put("x", 1, ttl=-0.5, now=0.0)
    c.put("a", 1, ttl=10.0, now=0.0)
    c.put("a", 2, ttl=0.0, now=1.0)
    assert c.size(now=1.0) == 0
    assert c.get("a", now=1.0) is None
