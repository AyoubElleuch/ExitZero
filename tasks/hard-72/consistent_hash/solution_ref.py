import bisect
import hashlib


def _h64(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")


class HashRing:
    def __init__(self, vnodes: int = 100) -> None:
        if vnodes <= 0:
            raise ValueError("vnodes must be > 0")
        self.vnodes = vnodes
        self._weights: dict[str, int] = {}
        self._hashes: list[int] = []
        self._ring: list[tuple[int, str]] = []

    def _rebuild(self) -> None:
        entries: list[tuple[int, str]] = []
        for node, w in self._weights.items():
            for i in range(self.vnodes * w):
                entries.append((_h64(f"{node}#{i}"), node))
        entries.sort(key=lambda x: (x[0], x[1]))
        self._ring = entries
        self._hashes = [e[0] for e in entries]

    def add_node(self, node: str, weight: int = 1) -> None:
        if weight <= 0:
            raise ValueError("weight must be > 0")
        self._weights[node] = weight
        self._rebuild()

    def remove_node(self, node: str) -> None:
        if node in self._weights:
            del self._weights[node]
            self._rebuild()

    def get_nodes(self, key: str, count: int = 1) -> list[str]:
        if count <= 0 or not self._ring:
            return []
        target = min(count, len(self._weights))
        h = _h64(key)
        idx = bisect.bisect_left(self._hashes, h)
        n = len(self._ring)
        out: list[str] = []
        seen: set[str] = set()
        for step in range(n):
            node = self._ring[(idx + step) % n][1]
            if node not in seen:
                seen.add(node)
                out.append(node)
                if len(out) == target:
                    break
        return out
