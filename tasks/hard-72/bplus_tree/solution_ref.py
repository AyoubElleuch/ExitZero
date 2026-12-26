import bisect


class _Leaf:
    def __init__(self) -> None:
        self.keys: list[int] = []
        self.vals: list[object] = []
        self.next: "_Leaf | None" = None


class _Internal:
    def __init__(self) -> None:
        self.keys: list[int] = []
        self.children: list[object] = []


class BPlusTree:
    def __init__(self, order: int = 4) -> None:
        if order < 3:
            raise ValueError("order must be >= 3")
        self.order = order
        self.max_keys = order - 1
        self.min_leaf = (order + 1) // 2 - 1
        if self.min_leaf < 1:
            self.min_leaf = 1
        self.min_internal = (order + 1) // 2 - 1
        self.root: object = _Leaf()
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def _find_leaf(self, key: int) -> _Leaf:
        node = self.root
        while isinstance(node, _Internal):
            idx = bisect.bisect_right(node.keys, key)
            node = node.children[idx]
        return node  # type: ignore[return-value]

    def get(self, key: int) -> object | None:
        leaf = self._find_leaf(key)
        idx = bisect.bisect_left(leaf.keys, key)
        if idx < len(leaf.keys) and leaf.keys[idx] == key:
            return leaf.vals[idx]
        return None

    def put(self, key: int, value: object) -> None:
        res = self._insert(self.root, key, value)
        if res is not None:
            sep, right = res
            new_root = _Internal()
            new_root.keys = [sep]
            new_root.children = [self.root, right]
            self.root = new_root

    def _insert(self, node: object, key: int, value: object):
        if isinstance(node, _Leaf):
            idx = bisect.bisect_left(node.keys, key)
            if idx < len(node.keys) and node.keys[idx] == key:
                node.vals[idx] = value
                return None
            node.keys.insert(idx, key)
            node.vals.insert(idx, value)
            self._size += 1
            if len(node.keys) <= self.max_keys:
                return None
            mid = len(node.keys) // 2
            right = _Leaf()
            right.keys = node.keys[mid:]
            right.vals = node.vals[mid:]
            node.keys = node.keys[:mid]
            node.vals = node.vals[:mid]
            right.next = node.next
            node.next = right
            return right.keys[0], right

        assert isinstance(node, _Internal)
        idx = bisect.bisect_right(node.keys, key)
        res = self._insert(node.children[idx], key, value)
        if res is None:
            return None
        sep, right_child = res
        node.keys.insert(idx, sep)
        node.children.insert(idx + 1, right_child)
        if len(node.keys) <= self.max_keys:
            return None
        mid = len(node.keys) // 2
        up_key = node.keys[mid]
        right = _Internal()
        right.keys = node.keys[mid + 1 :]
        right.children = node.children[mid + 1 :]
        node.keys = node.keys[:mid]
        node.children = node.children[: mid + 1]
        return up_key, right

    def range_query(self, lo: int, hi: int) -> list[tuple[int, object]]:
        if lo > hi:
            return []
        leaf: _Leaf | None = self._find_leaf(lo)
        out: list[tuple[int, object]] = []
        while leaf is not None:
            for k, v in zip(leaf.keys, leaf.vals):
                if k < lo:
                    continue
                if k > hi:
                    return out
                out.append((k, v))
            leaf = leaf.next
        return out

    def delete(self, key: int) -> bool:
        removed = self._delete(self.root, key)
        if isinstance(self.root, _Internal) and len(self.root.keys) == 0:
            self.root = self.root.children[0]
        return removed

    def _delete(self, node: object, key: int) -> bool:
        if isinstance(node, _Leaf):
            idx = bisect.bisect_left(node.keys, key)
            if idx >= len(node.keys) or node.keys[idx] != key:
                return False
            node.keys.pop(idx)
            node.vals.pop(idx)
            self._size -= 1
            return True

        assert isinstance(node, _Internal)
        idx = bisect.bisect_right(node.keys, key)
        child = node.children[idx]
        removed = self._delete(child, key)
        if not removed:
            return False

        if isinstance(child, _Leaf):
            if len(child.keys) < self.min_leaf:
                self._rebalance_leaf(node, idx)
        else:
            assert isinstance(child, _Internal)
            if len(child.keys) < self.min_internal:
                self._rebalance_internal(node, idx)
        return True

    def _rebalance_leaf(self, parent: _Internal, idx: int) -> None:
        child = parent.children[idx]
        assert isinstance(child, _Leaf)
        if idx > 0:
            left = parent.children[idx - 1]
            assert isinstance(left, _Leaf)
            if len(left.keys) > self.min_leaf:
                child.keys.insert(0, left.keys.pop())
                child.vals.insert(0, left.vals.pop())
                parent.keys[idx - 1] = child.keys[0]
                return
        if idx + 1 < len(parent.children):
            right = parent.children[idx + 1]
            assert isinstance(right, _Leaf)
            if len(right.keys) > self.min_leaf:
                child.keys.append(right.keys.pop(0))
                child.vals.append(right.vals.pop(0))
                parent.keys[idx] = right.keys[0]
                return
        # Merge
        if idx > 0:
            left = parent.children[idx - 1]
            assert isinstance(left, _Leaf)
            left.keys.extend(child.keys)
            left.vals.extend(child.vals)
            left.next = child.next
            parent.keys.pop(idx - 1)
            parent.children.pop(idx)
        else:
            right = parent.children[idx + 1]
            assert isinstance(right, _Leaf)
            child.keys.extend(right.keys)
            child.vals.extend(right.vals)
            child.next = right.next
            parent.keys.pop(idx)
            parent.children.pop(idx + 1)

    def _rebalance_internal(self, parent: _Internal, idx: int) -> None:
        child = parent.children[idx]
        assert isinstance(child, _Internal)
        if idx > 0:
            left = parent.children[idx - 1]
            assert isinstance(left, _Internal)
            if len(left.keys) > self.min_internal:
                child.keys.insert(0, parent.keys[idx - 1])
                child.children.insert(0, left.children.pop())
                parent.keys[idx - 1] = left.keys.pop()
                return
        if idx + 1 < len(parent.children):
            right = parent.children[idx + 1]
            assert isinstance(right, _Internal)
            if len(right.keys) > self.min_internal:
                child.keys.append(parent.keys[idx])
                child.children.append(right.children.pop(0))
                parent.keys[idx] = right.keys.pop(0)
                return
        if idx > 0:
            left = parent.children[idx - 1]
            assert isinstance(left, _Internal)
            left.keys.append(parent.keys.pop(idx - 1))
            left.keys.extend(child.keys)
            left.children.extend(child.children)
            parent.children.pop(idx)
        else:
            right = parent.children[idx + 1]
            assert isinstance(right, _Internal)
            child.keys.append(parent.keys.pop(idx))
            child.keys.extend(right.keys)
            child.children.extend(right.children)
            parent.children.pop(idx + 1)
