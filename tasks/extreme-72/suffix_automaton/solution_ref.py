class SuffixAutomaton:
    def __init__(self, text: str) -> None:
        self.text = text
        self.next: list[dict[str, int]] = [{}]
        self.link: list[int] = [-1]
        self.length: list[int] = [0]
        self.occ: list[int] = [0]
        last = 0
        for ch in text:
            cur = len(self.next)
            self.next.append({})
            self.link.append(0)
            self.length.append(self.length[last] + 1)
            self.occ.append(1)
            p = last
            while p != -1 and ch not in self.next[p]:
                self.next[p][ch] = cur
                p = self.link[p]
            if p == -1:
                self.link[cur] = 0
            else:
                q = self.next[p][ch]
                if self.length[p] + 1 == self.length[q]:
                    self.link[cur] = q
                else:
                    clone = len(self.next)
                    self.next.append(dict(self.next[q]))
                    self.link.append(self.link[q])
                    self.length.append(self.length[p] + 1)
                    self.occ.append(0)
                    while p != -1 and self.next[p].get(ch) == q:
                        self.next[p][ch] = clone
                        p = self.link[p]
                    self.link[q] = clone
                    self.link[cur] = clone
            last = cur

        # Propagate occurrence counts in reverse length order
        order = sorted(range(len(self.next)), key=lambda i: self.length[i], reverse=True)
        for u in order:
            if self.link[u] != -1:
                self.occ[self.link[u]] += self.occ[u]

        # Precompute number of distinct paths from each state (including empty at self)
        self._paths: list[int] = [1] * len(self.next)
        for u in order:
            total = 1
            for v in self.next[u].values():
                total += self._paths[v]
            self._paths[u] = total

    def distinct_substrings(self) -> int:
        return self._paths[0] - 1

    def count_occurrences(self, pattern: str) -> int:
        if pattern == "":
            return len(self.text) + 1
        cur = 0
        for ch in pattern:
            nxt = self.next[cur].get(ch)
            if nxt is None:
                return 0
            cur = nxt
        return self.occ[cur]

    def kth_distinct(self, k: int) -> str | None:
        if k < 1 or k > self.distinct_substrings():
            return None
        out: list[str] = []
        cur = 0
        rem = k
        while rem > 0:
            for ch in sorted(self.next[cur]):
                nxt = self.next[cur][ch]
                cnt = self._paths[nxt]
                if rem <= cnt:
                    out.append(ch)
                    rem -= 1
                    cur = nxt
                    break
                rem -= cnt
        return "".join(out)

    def longest_common_substring(self, other: str) -> str:
        cur = 0
        cur_len = 0
        best_len = 0
        best_end = 0
        for i, ch in enumerate(other):
            while cur != 0 and ch not in self.next[cur]:
                cur = self.link[cur]
                cur_len = self.length[cur]
            if ch in self.next[cur]:
                cur = self.next[cur][ch]
                cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_end = i + 1
        return other[best_end - best_len : best_end]
