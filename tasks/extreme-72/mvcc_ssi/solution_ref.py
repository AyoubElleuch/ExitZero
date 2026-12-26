class _Tx:
    def __init__(self, tid: int, snap_ts: int) -> None:
        self.tid = tid
        self.snap_ts = snap_ts
        self.commit_ts: int | None = None
        self.status = "active"  # active, committed, aborted
        self.reads: set[str] = set()
        self.writes: dict[str, object] = {}


class SSIDB:
    def __init__(self) -> None:
        self._ts = 0
        self._next_tid = 1
        self._versions: dict[str, list[tuple[int, object]]] = {}
        self._txs: dict[int, _Tx] = {}

    def begin(self) -> int:
        tid = self._next_tid
        self._next_tid += 1
        self._txs[tid] = _Tx(tid, self._ts)
        return tid

    def read(self, tx: int, key: str) -> object | None:
        t = self._txs[tx]
        if t.status != "active":
            raise ValueError("Transaction not active")
        t.reads.add(key)
        if key in t.writes:
            return t.writes[key]
        vers = self._versions.get(key)
        if not vers:
            return None
        for vts, val in reversed(vers):
            if vts <= t.snap_ts:
                return val
        return None

    def write(self, tx: int, key: str, value: object) -> None:
        t = self._txs[tx]
        if t.status != "active":
            raise ValueError("Transaction not active")
        t.writes[key] = value

    def abort(self, tx: int) -> None:
        t = self._txs[tx]
        if t.status == "active":
            t.status = "aborted"

    def _has_rw_cycle(self, cand: _Tx) -> bool:
        # Build conflict graph among committed transactions + cand
        # Edge u -> v if:
        #  - wr/ww: u committed with commit_ts <= v.snap_ts (or u wrote k that v overwrote)
        #  - rw (antidependency): u read k, v wrote k, and v was not visible to u (v.commit_ts is None or v.commit_ts > u.snap_ts)
        nodes = [t for t in self._txs.values() if t.status == "committed"] + [cand]
        adj: dict[int, set[int]] = {t.tid: set() for t in nodes}
        cand_cts = self._ts + 1

        def eff_cts(t: _Tx) -> int:
            return cand_cts if t.tid == cand.tid else (t.commit_ts or 0)

        for u in nodes:
            for v in nodes:
                if u.tid == v.tid:
                    continue
                u_cts = eff_cts(u)
                v_cts = eff_cts(v)
                # rw: u read key that v wrote after u's snapshot
                if (u.reads & v.writes.keys()) and v_cts > u.snap_ts:
                    adj[u.tid].add(v.tid)
                # wr: u wrote key that v read from u's committed version
                if (u.writes.keys() & v.reads) and u_cts <= v.snap_ts:
                    adj[u.tid].add(v.tid)
                # ww: u wrote key before v wrote same key
                if (u.writes.keys() & v.writes.keys()) and u_cts < v_cts:
                    adj[u.tid].add(v.tid)

        # Check if cand.tid is in a cycle
        visited: set[int] = set()
        stack = list(adj[cand.tid])
        while stack:
            cur = stack.pop()
            if cur == cand.tid:
                return True
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(adj[cur])
        return False

    def commit(self, tx: int) -> bool:
        t = self._txs[tx]
        if t.status != "active":
            return False
        # 1. First-committer-wins (write-write conflict)
        for k in t.writes:
            vers = self._versions.get(k)
            if vers and vers[-1][0] > t.snap_ts:
                t.status = "aborted"
                return False
        # 2. Serializable Snapshot Isolation cycle check
        if t.writes and self._has_rw_cycle(t):
            t.status = "aborted"
            return False
        self._ts += 1
        t.commit_ts = self._ts
        t.status = "committed"
        for k, v in t.writes.items():
            self._versions.setdefault(k, []).append((self._ts, v))
        return True
