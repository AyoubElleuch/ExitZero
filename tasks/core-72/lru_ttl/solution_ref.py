from collections import OrderedDict
from typing import Optional


class LRUTTLCache:
    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._cap = int(capacity)
        self._items: OrderedDict[str, tuple[object, Optional[float]]] = OrderedDict()

    def _purge(self, now: float) -> None:
        now_f = float(now)
        expired = [k for k, (_, exp) in self._items.items() if exp is not None and now_f >= exp]
        for k in expired:
            del self._items[k]

    def get(self, key: str, now: float, default: object = None) -> object:
        self._purge(now)
        item = self._items.get(key)
        if item is None:
            return default
        self._items.move_to_end(key)
        return item[0]

    def put(self, key: str, value: object, ttl: Optional[float], now: float) -> None:
        if ttl is not None and ttl < 0:
            raise ValueError("ttl must be >= 0 or None")
        self._purge(now)
        if ttl == 0:
            self._items.pop(key, None)
            return
        exp = None if ttl is None else float(now) + float(ttl)
        if key in self._items:
            self._items[key] = (value, exp)
            self._items.move_to_end(key)
            return
        if len(self._items) >= self._cap:
            self._items.popitem(last=False)
        self._items[key] = (value, exp)

    def size(self, now: float) -> int:
        self._purge(now)
        return len(self._items)
