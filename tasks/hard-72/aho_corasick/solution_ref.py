from collections import deque


class AhoCorasick:
    def __init__(self, patterns: list[str]) -> None:
        self._goto: list[dict[str, int]] = [{}]
        self._fail: list[int] = [0]
        self._out: list[list[str]] = [[]]

        seen: set[str] = set()
        for pat in patterns:
            if not pat or pat in seen:
                continue
            seen.add(pat)
            cur = 0
            for ch in pat:
                nxt = self._goto[cur].get(ch)
                if nxt is None:
                    nxt = len(self._goto)
                    self._goto[cur][ch] = nxt
                    self._goto.append({})
                    self._fail.append(0)
                    self._out.append([])
                cur = nxt
            self._out[cur].append(pat)

        q: deque[int] = deque()
        for ch, nxt in self._goto[0].items():
            self._fail[nxt] = 0
            q.append(nxt)

        while q:
            u = q.popleft()
            for ch, v in self._goto[u].items():
                f = self._fail[u]
                while f != 0 and ch not in self._goto[f]:
                    f = self._fail[f]
                self._fail[v] = self._goto[f].get(ch, 0)
                if self._out[self._fail[v]]:
                    self._out[v].extend(self._out[self._fail[v]])
                q.append(v)

    def search(self, text: str) -> list[tuple[int, int, str]]:
        res: list[tuple[int, int, str]] = []
        state = 0
        for idx, ch in enumerate(text):
            while state != 0 and ch not in self._goto[state]:
                state = self._fail[state]
            state = self._goto[state].get(ch, 0)
            if self._out[state]:
                end = idx + 1
                for pat in self._out[state]:
                    res.append((end - len(pat), end, pat))
        res.sort()
        return res
