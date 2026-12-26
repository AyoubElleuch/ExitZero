class _Node:
    def __init__(self, nid: tuple[int, str], ch: str) -> None:
        self.id = nid
        self.ch = ch
        self.deleted = False


class RGADoc:
    def __init__(self, replica_id: str) -> None:
        self.replica_id = replica_id
        self.clock = 0
        self._nodes: list[_Node] = []
        self._by_id: dict[tuple[int, str], _Node] = {}
        self._applied: set[tuple] = set()
        self._pending: list[dict] = []

    def _visible_nodes(self) -> list[_Node]:
        return [n for n in self._nodes if not n.deleted]

    def text(self) -> str:
        return "".join(n.ch for n in self._nodes if not n.deleted)

    def local_insert(self, index: int, ch: str) -> dict:
        vis = self._visible_nodes()
        if index < 0 or index > len(vis):
            raise IndexError("insert index out of range")
        after_id = None if index == 0 else list(vis[index - 1].id)
        self.clock += 1
        op = {
            "type": "ins",
            "id": [self.clock, self.replica_id],
            "after": after_id,
            "ch": ch,
        }
        self.apply(op)
        return op

    def local_delete(self, index: int) -> dict:
        vis = self._visible_nodes()
        if index < 0 or index >= len(vis):
            raise IndexError("delete index out of range")
        target = vis[index]
        self.clock += 1
        op = {
            "type": "del",
            "target": list(target.id),
        }
        self.apply(op)
        return op

    def _try_apply(self, op: dict) -> bool:
        if op["type"] == "ins":
            nid = (int(op["id"][0]), str(op["id"][1]))
            key = ("ins", nid)
            if key in self._applied:
                return True
            after = None if op["after"] is None else (int(op["after"][0]), str(op["after"][1]))
            if after is not None and after not in self._by_id:
                return False
            self.clock = max(self.clock, nid[0])
            pos = 0
            if after is not None:
                for idx, node in enumerate(self._nodes):
                    if node.id == after:
                        pos = idx + 1
                        break
            # Skip siblings with strictly greater ID
            while pos < len(self._nodes) and self._nodes[pos].id > nid:
                pos += 1
            node = _Node(nid, str(op["ch"]))
            self._nodes.insert(pos, node)
            self._by_id[nid] = node
            self._applied.add(key)
            return True
        elif op["type"] == "del":
            tid = (int(op["target"][0]), str(op["target"][1]))
            key = ("del", tid)
            if key in self._applied:
                return True
            node = self._by_id.get(tid)
            if node is None:
                return False
            node.deleted = True
            self._applied.add(key)
            return True
        return True

    def apply(self, op: dict) -> None:
        if not self._try_apply(op):
            self._pending.append(op)
            return
        progressed = True
        while progressed and self._pending:
            progressed = False
            still: list[dict] = []
            for p in self._pending:
                if self._try_apply(p):
                    progressed = True
                else:
                    still.append(p)
            self._pending = still
