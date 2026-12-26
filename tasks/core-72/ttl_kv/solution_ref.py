from typing import Optional


class TTLStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[object, Optional[float]]] = {}

    def set(self, key: str, value: object, ttl: Optional[float], now: float) -> None:
        if ttl is not None and ttl < 0:
            raise ValueError("ttl must be >= 0 or None")
        expires_at = None if ttl is None else float(now) + float(ttl)
        self._data[key] = (value, expires_at)

    def get(self, key: str, now: float, default: object = None) -> object:
        item = self._data.get(key)
        if item is None:
            return default
        val, exp = item
        if exp is not None and float(now) >= exp:
            del self._data[key]
            return default
        return val

    def delete(self, key: str) -> bool:
        return self._data.pop(key, None) is not None

    def keys(self, now: float) -> list[str]:
        now_f = float(now)
        expired = [k for k, (_, exp) in self._data.items() if exp is not None and now_f >= exp]
        for k in expired:
            del self._data[k]
        return sorted(self._data.keys())
