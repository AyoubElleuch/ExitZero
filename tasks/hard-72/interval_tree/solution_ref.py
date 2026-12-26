class _Node:
    def __init__(self, lo: int, hi: int, label: str) -> None:
        self.lo = lo
        self.hi = hi
        self.label = label
        self.max_hi = hi
        self.height = 1
        self.left: "_Node | None" = None
        self.right: "_Node | None" = None


def _h(n: _Node | None) -> int:
    return n.height if n else 0


def _upd(n: _Node) -> None:
    n.height = 1 + max(_h(n.left), _h(n.right))
    m = n.hi
    if n.left and n.left.max_hi > m:
        m = n.left.max_hi
    if n.right and n.right.max_hi > m:
        m = n.right.max_hi
    n.max_hi = m


def _rot_r(y: _Node) -> _Node:
    x = y.left
    assert x is not None
    y.left = x.right
    x.right = y
    _upd(y)
    _upd(x)
    return x


def _rot_l(x: _Node) -> _Node:
    y = x.right
    assert y is not None
    x.right = y.left
    y.left = x
    _upd(x)
    _upd(y)
    return y


def _rebal(n: _Node) -> _Node:
    _upd(n)
    bf = _h(n.left) - _h(n.right)
    if bf > 1:
        assert n.left is not None
        if _h(n.left.left) < _h(n.left.right):
            n.left = _rot_l(n.left)
        return _rot_r(n)
    if bf < -1:
        assert n.right is not None
        if _h(n.right.right) < _h(n.right.left):
            n.right = _rot_r(n.right)
        return _rot_l(n)
    return n


class IntervalTree:
    def __init__(self) -> None:
        self._root: _Node | None = None

    def insert(self, lo: int, hi: int, label: str = "") -> None:
        if lo > hi:
            raise ValueError("lo must be <= hi")
        key = (lo, hi, label)

        def _ins(n: _Node | None) -> _Node:
            if n is None:
                return _Node(lo, hi, label)
            if key < (n.lo, n.hi, n.label):
                n.left = _ins(n.left)
            else:
                n.right = _ins(n.right)
            return _rebal(n)

        self._root = _ins(self._root)

    def delete(self, lo: int, hi: int, label: str = "") -> bool:
        key = (lo, hi, label)
        removed = [False]

        def _min_node(n: _Node) -> _Node:
            while n.left is not None:
                n = n.left
            return n

        def _del(n: _Node | None, target: tuple[int, int, str]) -> _Node | None:
            if n is None:
                return None
            nkey = (n.lo, n.hi, n.label)
            if target < nkey:
                n.left = _del(n.left, target)
            elif target > nkey:
                n.right = _del(n.right, target)
            else:
                removed[0] = True
                if n.left is None:
                    return n.right
                if n.right is None:
                    return n.left
                succ = _min_node(n.right)
                n.lo, n.hi, n.label = succ.lo, succ.hi, succ.label
                n.right = _del(n.right, (succ.lo, succ.hi, succ.label))
            return _rebal(n)

        self._root = _del(self._root, key)
        return removed[0]

    def overlap(self, lo: int, hi: int) -> list[tuple[int, int, str]]:
        if lo > hi:
            return []
        out: list[tuple[int, int, str]] = []

        def _q(n: _Node | None) -> None:
            if n is None or n.max_hi < lo:
                return
            if n.left is not None and n.left.max_hi >= lo:
                _q(n.left)
            if n.lo <= hi and lo <= n.hi:
                out.append((n.lo, n.hi, n.label))
            if n.right is not None and n.lo <= hi:
                _q(n.right)

        _q(self._root)
        out.sort()
        return out

    def stab(self, point: int) -> list[tuple[int, int, str]]:
        return self.overlap(point, point)
