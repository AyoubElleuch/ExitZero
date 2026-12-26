class TokenBucket:
    def __init__(self, rate: float, capacity: float, start_time: float = 0.0) -> None:
        if rate <= 0 or capacity <= 0:
            raise ValueError("rate and capacity must be positive")
        self._rate = float(rate)
        self._capacity = float(capacity)
        self._tokens = float(capacity)
        self._last_time = float(start_time)

    def _refill(self, now: float) -> None:
        now_f = float(now)
        if now_f > self._last_time:
            elapsed = now_f - self._last_time
            self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
            self._last_time = now_f

    def available(self, now: float = 0.0) -> float:
        self._refill(now)
        return self._tokens

    def allow(self, tokens: float = 1.0, now: float = 0.0) -> bool:
        if tokens < 0:
            raise ValueError("tokens must be non-negative")
        self._refill(now)
        req = float(tokens)
        if self._tokens + 1e-12 >= req:
            self._tokens = max(0.0, self._tokens - req)
            return True
        return False
