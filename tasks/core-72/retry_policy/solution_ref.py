import random
from typing import Optional


def compute_delay(
    attempt: int,
    base_s: float,
    cap_s: float,
    rng: random.Random,
    retry_after_s: Optional[float] = None,
) -> float:
    if attempt < 0 or base_s <= 0 or cap_s <= 0:
        raise ValueError("invalid backoff parameters")
    if retry_after_s is not None:
        if retry_after_s < 0:
            raise ValueError("retry_after_s must be >= 0")
        return min(float(cap_s), float(retry_after_s))
    upper = min(float(cap_s), float(base_s) * (2 ** int(attempt)))
    return float(rng.uniform(0.0, upper))
