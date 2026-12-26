MOD = 998244353
G = 3


def _ntt(a: list[int], invert: bool) -> None:
    n = len(a)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]

    length = 2
    while length <= n:
        wlen = pow(G, (MOD - 1) // length, MOD)
        if invert:
            wlen = pow(wlen, MOD - 2, MOD)
        half = length >> 1
        for i in range(0, n, length):
            w = 1
            for k in range(half):
                u = a[i + k]
                v = (a[i + k + half] * w) % MOD
                a[i + k] = (u + v) % MOD
                a[i + k + half] = (u - v) % MOD
                w = (w * wlen) % MOD
        length <<= 1

    if invert:
        inv_n = pow(n, MOD - 2, MOD)
        for i in range(n):
            a[i] = (a[i] * inv_n) % MOD


def poly_mul(a: list[int], b: list[int]) -> list[int]:
    if not a or not b:
        return []
    need = len(a) + len(b) - 1
    size = 1
    while size < need:
        size <<= 1
    fa = [x % MOD for x in a] + [0] * (size - len(a))
    fb = [x % MOD for x in b] + [0] * (size - len(b))
    _ntt(fa, False)
    _ntt(fb, False)
    for i in range(size):
        fa[i] = (fa[i] * fb[i]) % MOD
    _ntt(fa, True)
    res = fa[:need]
    while res and res[-1] == 0:
        res.pop()
    return res


def poly_inv(a: list[int], n: int) -> list[int]:
    if n <= 0:
        return []
    if not a or a[0] % MOD == 0:
        raise ValueError("Constant term must be non-zero mod MOD")
    b = [pow(a[0] % MOD, MOD - 2, MOD)]
    cur = 1
    while cur < n:
        nxt = min(n, cur * 2)
        a_trunc = a[:nxt]
        prod = poly_mul(a_trunc, b)[:nxt]
        two_minus = [(MOD - x) % MOD for x in prod]
        if not two_minus:
            two_minus = [2]
        else:
            two_minus[0] = (two_minus[0] + 2) % MOD
        b = poly_mul(b, two_minus)[:nxt]
        if len(b) < nxt:
            b.extend([0] * (nxt - len(b)))
        cur = nxt
    return b[:n]
