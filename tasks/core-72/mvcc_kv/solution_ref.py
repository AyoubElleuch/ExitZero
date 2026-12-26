import bisect
from typing import Optional

_TOMBSTONE = object()


class MVCCStore:
    def __init__(self) -> None:
        self._rev = 0
        self._revs: dict[str, list[int]] = {}
        self._vals: dict[str, list[object]] = {}

    def put(self, key: str, value: object) -> int:
        self._rev += 1
        self._revs.setdefault(key, []).append(self._rev)
        self._vals.setdefault(key, []).append(value)
        return self._rev

    def delete(self, key: str) -> int:
        self._rev += 1
        self._revs.setdefault(key, []).append(self._rev)
        self._vals.setdefault(key, []).append(_TOMBSTONE)
        return self._rev

    def get(self, key: str, rev: Optional[int] = None) -> object:
        target = self._rev if rev is None else int(rev)
        if target < 0:
            raise ValueError("rev must be >= 0")
        revs = self._revs.get(key)
        if not revs:
            return None
        idx = bisect.bisect_right(revs, target) - 1
        if idx < 0:
            return None
        val = self._vals[key][idx]
        return None if val is _TOMBSTONE else val

    def scan(self, prefix: str, rev: Optional[int] = None) -> list[tuple[str, object]]:
        target = self._rev if rev is None else int(rev)
        if target < 0:
            raise ValueError("rev must be >= 0")
        out: list[tuple[str, object]] = []
        for k in sorted(self._revs.keys()):
            if not k.startswith(prefix):
                continue
            revs = self._revs[k]
            idx = bisect.bisect_right(revs, target) - 1
            if idx < 0:
                continue
            val = self._vals[k][idx]
            if val is not _TOMBSTONE:
                out.append((k, val))
        return out
