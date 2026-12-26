from collections import deque


class _State:
    def __init__(self, sid: int) -> None:
        self.id = sid
        self.eps: list["_State"] = []
        self.trans: list[tuple[object, "_State"]] = []


class _NFA:
    def __init__(self) -> None:
        self._next_id = 0

    def state(self) -> _State:
        s = _State(self._next_id)
        self._next_id += 1
        return s

    def build_nfa(self, pattern: str) -> tuple[_State, _State]:
        tokens = self._tokenize(pattern)
        pos = [0]

        def parse_alt() -> tuple[_State, _State]:
            s1, e1 = parse_concat()
            branches = [(s1, e1)]
            while pos[0] < len(tokens) and tokens[pos[0]] == ("ALT", None):
                pos[0] += 1
                branches.append(parse_concat())
            if len(branches) == 1:
                return branches[0]
            start = self.state()
            end = self.state()
            for bs, be in branches:
                start.eps.append(bs)
                be.eps.append(end)
            return start, end

        def parse_concat() -> tuple[_State, _State]:
            parts = []
            while pos[0] < len(tokens) and tokens[pos[0]][0] not in ("ALT", "RPAREN"):
                parts.append(parse_quant())
            if not parts:
                s = self.state()
                return s, s
            start, cur_end = parts[0]
            for ps, pe in parts[1:]:
                cur_end.eps.append(ps)
                cur_end = pe
            return start, cur_end

        def parse_quant() -> tuple[_State, _State]:
            s, e = parse_atom()
            while pos[0] < len(tokens) and tokens[pos[0]][0] == "QUANT":
                q = tokens[pos[0]][1]
                pos[0] += 1
                ns = self.state()
                ne = self.state()
                if q == "*":
                    ns.eps.extend([s, ne])
                    e.eps.extend([s, ne])
                elif q == "+":
                    ns.eps.append(s)
                    e.eps.extend([s, ne])
                elif q == "?":
                    ns.eps.extend([s, ne])
                    e.eps.append(ne)
                s, e = ns, ne
            return s, e

        def parse_atom() -> tuple[_State, _State]:
            if pos[0] >= len(tokens):
                raise ValueError("Unexpected end of pattern")
            kind, val = tokens[pos[0]]
            if kind == "LPAREN":
                pos[0] += 1
                s, e = parse_alt()
                if pos[0] >= len(tokens) or tokens[pos[0]][0] != "RPAREN":
                    raise ValueError("Unmatched '('")
                pos[0] += 1
                return s, e
            if kind == "PRED":
                pos[0] += 1
                s = self.state()
                e = self.state()
                s.trans.append((val, e))
                return s, e
            raise ValueError(f"Unexpected token: {kind}")

        start, end = parse_alt()
        if pos[0] != len(tokens):
            raise ValueError("Unmatched ')'")
        return start, end

    def _tokenize(self, pat: str) -> list[tuple[str, object]]:
        out: list[tuple[str, object]] = []
        i = 0
        n = len(pat)
        while i < n:
            ch = pat[i]
            if ch == "(":
                out.append(("LPAREN", None))
                i += 1
            elif ch == ")":
                out.append(("RPAREN", None))
                i += 1
            elif ch == "|":
                out.append(("ALT", None))
                i += 1
            elif ch in "*+?":
                if not out or out[-1][0] in ("LPAREN", "ALT", "QUANT"):
                    raise ValueError(f"Invalid quantifier '{ch}'")
                out.append(("QUANT", ch))
                i += 1
            elif ch == ".":
                out.append(("PRED", lambda c: c != "\n"))
                i += 1
            elif ch == "\\":
                if i + 1 >= n:
                    raise ValueError("Trailing backslash")
                nxt = pat[i + 1]
                out.append(("PRED", self._escape_pred(nxt)))
                i += 2
            elif ch == "[":
                pred, i = self._parse_class(pat, i + 1)
                out.append(("PRED", pred))
            else:
                lit = ch
                out.append(("PRED", lambda c, target=lit: c == target))
                i += 1
        return out

    def _escape_pred(self, nxt: str):
        if nxt == "d":
            return lambda c: "0" <= c <= "9"
        if nxt == "w":
            return lambda c: c.isalnum() or c == "_"
        if nxt == "s":
            return lambda c: c in " \t\n\r\f\v"
        return lambda c, target=nxt: c == target

    def _parse_class(self, pat: str, i: int):
        n = len(pat)
        if i >= n:
            raise ValueError("Unclosed '['")
        neg = False
        if pat[i] == "^":
            neg = True
            i += 1
        preds = []
        first = True
        while i < n and (pat[i] != "]" or first):
            first = False
            if pat[i] == "\\":
                if i + 1 >= n:
                    raise ValueError("Trailing backslash in class")
                nxt = pat[i + 1]
                if nxt in ("d", "w", "s"):
                    preds.append(self._escape_pred(nxt))
                    i += 2
                    continue
                c1 = nxt
                i += 2
            else:
                c1 = pat[i]
                i += 1
            if i + 1 < n and pat[i] == "-" and pat[i + 1] != "]":
                i += 1
                if pat[i] == "\\":
                    if i + 1 >= n:
                        raise ValueError("Trailing backslash in range")
                    c2 = pat[i + 1]
                    i += 2
                else:
                    c2 = pat[i]
                    i += 1
                if ord(c1) > ord(c2):
                    raise ValueError("Invalid range")
                preds.append(lambda c, lo=c1, hi=c2: lo <= c <= hi)
            else:
                preds.append(lambda c, t=c1: c == t)
        if i >= n or pat[i] != "]":
            raise ValueError("Unclosed '['")
        if neg:
            return (lambda c, ps=preds: not any(p(c) for p in ps)), i + 1
        return (lambda c, ps=preds: any(p(c) for p in ps)), i + 1


def _eps_closure(states: list[_State]) -> dict[int, _State]:
    seen: dict[int, _State] = {}
    q = deque(states)
    while q:
        st = q.popleft()
        if st.id in seen:
            continue
        seen[st.id] = st
        for nxt in st.eps:
            if nxt.id not in seen:
                q.append(nxt)
    return seen


def _step(cur: dict[int, _State], ch: str) -> dict[int, _State]:
    nxt_list: list[_State] = []
    for st in cur.values():
        for pred, target in st.trans:
            if pred(ch):
                nxt_list.append(target)
    return _eps_closure(nxt_list)


def nfa_fullmatch(pattern: str, text: str) -> bool:
    start, end = _NFA().build_nfa(pattern)
    cur = _eps_closure([start])
    for ch in text:
        cur = _step(cur, ch)
        if not cur:
            return False
    return end.id in cur


def nfa_search(pattern: str, text: str) -> tuple[int, int] | None:
    start, end = _NFA().build_nfa(pattern)
    n = len(text)
    for i in range(n + 1):
        cur = _eps_closure([start])
        best_end = i if end.id in cur else None
        for j in range(i, n):
            cur = _step(cur, text[j])
            if not cur:
                break
            if end.id in cur:
                best_end = j + 1
        if best_end is not None:
            return (i, best_end)
    return None
