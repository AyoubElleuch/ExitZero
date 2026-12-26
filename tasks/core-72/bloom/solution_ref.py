import hashlib
import math


class BloomFilter:
    def __init__(self, m: int, k: int) -> None:
        if m < 1 or k < 1:
            raise ValueError("m and k must be >= 1")
        self._m = int(m)
        self._k = int(k)
        self._bits = bytearray(self._m)
        self._n = 0

    def positions(self, item: str) -> list[int]:
        digest = hashlib.sha256(item.encode("utf-8")).digest()
        h1 = int.from_bytes(digest[0:8], "big")
        h2 = int.from_bytes(digest[8:16], "big") | 1
        return [(h1 + i * h2) % self._m for i in range(self._k)]

    def add(self, item: str) -> None:
        for pos in self.positions(item):
            self._bits[pos] = 1
        self._n += 1

    def __contains__(self, item: str) -> bool:
        return all(self._bits[pos] == 1 for pos in self.positions(item))

    def estimated_fpr(self) -> float:
        if self._n == 0:
            return 0.0
        return float((1.0 - math.exp(-self._k * self._n / self._m)) ** self._k)
