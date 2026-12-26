class _Node:
    def __init__(self, key: int, val: object, left: "_Node | None" = None, right: "_Node | None" = None) -> None:
        self.key = key
        self.val = val
        self.left = left
        self.right = right
        lh = left.height if left else 0
        rh = right.height if right else 0
        self.height = 1 + (lh if lh > rh else rh)
        self.size = 1 + (left.size if left else 0) + (right.size if right else 0)


def _h(n: _Node | None) -> int:
    return n.height if n else 0


def _rot_r(y: _Node) -> _Node:
    x = y.left
    assert x is not None
    new_y = _Node(y.key, y.val, x.right, y.right)
    return _Node(x.key, x.val, x.left, new_y)


def _rot_l(x: _Node) -> _Node:
    y = x.right
    assert y is not None
    new_x = _Node(x.key, x.val, x.left, y.left)
    return _Node(y.key, y.val, new_x, y.right)


def _balance(n: _Node) -> _Node:
    bf = _h(n.left) - _h(n.right)
    if bf > 1:
        assert n.left is not None
        if _h(n.left.left) < _h(n.left.right):
            n = _Node(n.key, n.val, _rot_l(n.left), n.right)
        return _rot_r(n)
    if bf < -1:
        assert n.right is not None
        if _h(n.right.right) < _h(n.right.left):
            n = _Node(n.key, n.val, n.left, _rot_r(n.right))
        return _rot_l(n)
    return n


def _insert(n: _Node | None, key: int, val: object) -> _Node:
    if n is None:
        return _Node(key, val)
    if key == n.key:
        return _Node(key, val, n.left, n.right)
    if key < n.key:
        return _balance(_Node(n.key, n.val, _insert(n.left, key, val), n.right))
    return _balance(_Node(n.key, n.val, n.left, _insert(n.right, key, val)))


def _pop_min(n: _Node) -> tuple[_Node, _Node | None]:
    if n.left is None:
        return n, n.right
    mn, new_left = _pop_min(n.left)
    return mn, _balance(_Node(n.key, n.val, new_left, n.right))


def _delete(n: _Node | None, key: int) -> _Node | None:
    if n is None:
        return None
    if key < n.key:
        nl = _delete(n.left, key)
        if nl is n.left:
            return n
        return _balance(_Node(n.key, n.val, nl, n.right))
    if key > n.key:
        nr = _delete(n.right, key)
        if nr is n.right:
            return n
        return _balance(_Node(n.key, n.val, n.left, nr))
    if n.left is None:
        return n.right
    if n.right is None:
        return n.left
    mn, new_right = _pop_min(n.right)
    return _balance(_Node(mn.key, mn.val, n.left, new_right))


class PersistentMap:
    def __init__(self, _root: _Node | None = None) -> None:
        self._root = _root

    def __len__(self) -> int:
        return self._root.size if self._root else 0

    def get(self, key: int) -> object | None:
        cur = self._root
        while cur is not None:
            if key == cur.key:
                return cur.val
            cur = cur.left if key < cur.key else cur.right
        return None

    def set(self, key: int, value: object) -> "PersistentMap":
        return PersistentMap(_insert(self._root, key, value))

    def delete(self, key: int) -> "PersistentMap":
        nr = _delete(self._root, key)
        if nr is self._root:
            return self
        return PersistentMap(nr)

    def items(self) -> list[tuple[int, object]]:
        out: list[tuple[int, object]] = []
        stack: list[_Node] = []
        cur = self._root
        while cur is not None or stack:
            while cur is not None:
                stack.append(cur)
                cur = cur.left
            cur = stack.pop()
            out.append((cur.key, cur.val))
            cur = cur.right
        return out
