class RaftLog:
    def __init__(self) -> None:
        self._snap_idx = 0
        self._snap_term = 0
        self._entries: list[tuple[int, object]] = []
        self._commit = 0

    def last_index(self) -> int:
        return self._snap_idx + len(self._entries)

    def commit_index(self) -> int:
        return self._commit

    def term_at(self, idx: int) -> int | None:
        if idx < self._snap_idx or idx > self.last_index():
            return None
        if idx == self._snap_idx:
            return self._snap_term
        return self._entries[idx - self._snap_idx - 1][0]

    def append_local(self, term: int, cmd: object) -> int:
        self._entries.append((term, cmd))
        return self.last_index()

    def append_entries(
        self,
        prev_idx: int,
        prev_term: int,
        entries: list[tuple[int, object]],
        leader_commit: int,
    ) -> bool:
        if prev_idx > self.last_index():
            return False
        if prev_idx >= self._snap_idx:
            if self.term_at(prev_idx) != prev_term:
                return False
        # Merge entries starting at prev_idx + 1
        for i, (eterm, ecmd) in enumerate(entries):
            idx = prev_idx + 1 + i
            if idx <= self._snap_idx:
                continue
            pos = idx - self._snap_idx - 1
            if pos < len(self._entries):
                if self._entries[pos][0] != eterm:
                    del self._entries[pos:]
                    self._entries.append((eterm, ecmd))
            else:
                self._entries.append((eterm, ecmd))
        last_new = prev_idx + len(entries)
        if leader_commit > self._commit:
            self._commit = max(self._commit, min(leader_commit, last_new))
        return True

    def install_snapshot(self, last_included_idx: int, last_included_term: int) -> None:
        if last_included_idx <= self._snap_idx:
            return
        if last_included_idx <= self.last_index() and self.term_at(last_included_idx) == last_included_term:
            cut = last_included_idx - self._snap_idx
            self._entries = self._entries[cut:]
        else:
            self._entries = []
        self._snap_idx = last_included_idx
        self._snap_term = last_included_term
        if last_included_idx > self._commit:
            self._commit = last_included_idx
