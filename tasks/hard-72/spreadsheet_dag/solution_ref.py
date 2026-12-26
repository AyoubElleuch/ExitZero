import re
from collections import deque

_CELL_RE = re.compile(r"^[A-Z][1-9][0-9]?$")
_TOK_RE = re.compile(
    r"\s*(?:"
    r"(?P<RANGE>[A-Za-z][1-9][0-9]?:[A-Za-z][1-9][0-9]?)"
    r"|(?P<NUM>\d+(?:\.\d+)?)"
    r"|(?P<ID>[A-Za-z][A-Za-z0-9]*)"
    r"|(?P<OP>[+\-*/(),])"
    r"|(?P<BAD>.)"
    r")"
)


def _expand_range(rng: str) -> list[str]:
    a, b = rng.upper().split(":")
    c1, r1 = ord(a[0]), int(a[1:])
    c2, r2 = ord(b[0]), int(b[1:])
    lo_c, hi_c = min(c1, c2), max(c1, c2)
    lo_r, hi_r = min(r1, r2), max(r1, r2)
    return [f"{chr(c)}{r}" for c in range(lo_c, hi_c + 1) for r in range(lo_r, hi_r + 1)]


class Spreadsheet:
    def __init__(self) -> None:
        self._raw: dict[str, str | float] = {}
        self._deps: dict[str, set[str]] = {}
        self._rdeps: dict[str, set[str]] = {}
        self._vals: dict[str, float | str] = {}
        self._recalcs = 0

    def recalc_count(self) -> int:
        return self._recalcs

    def get_value(self, cell: str) -> float | str:
        return self._vals.get(cell.upper(), 0.0)

    def _extract_deps(self, formula: str) -> set[str]:
        deps: set[str] = set()
        for m in _TOK_RE.finditer(formula):
            if m.lastgroup == "RANGE":
                deps.update(_expand_range(m.group("RANGE")))
            elif m.lastgroup == "ID":
                u = m.group("ID").upper()
                if _CELL_RE.match(u):
                    deps.add(u)
        return deps

    def set_cell(self, cell: str, raw: str | int | float) -> None:
        c = cell.upper()
        for old_d in self._deps.get(c, set()):
            self._rdeps.get(old_d, set()).discard(c)

        if isinstance(raw, (int, float)):
            self._raw[c] = float(raw)
            self._deps[c] = set()
        else:
            s = raw.strip()
            if s.startswith("="):
                self._raw[c] = s
                deps = self._extract_deps(s[1:])
                self._deps[c] = deps
                for d in deps:
                    self._rdeps.setdefault(d, set()).add(c)
            else:
                self._raw[c] = float(s)
                self._deps[c] = set()

        # Collect only dirty subgraph reachable from c
        dirty: set[str] = {c}
        q = deque([c])
        while q:
            cur = q.popleft()
            for nxt in self._rdeps.get(cur, set()):
                if nxt not in dirty:
                    dirty.add(nxt)
                    q.append(nxt)

        # Topological sort within dirty subgraph
        indeg: dict[str, int] = {u: 0 for u in dirty}
        for u in dirty:
            for d in self._deps.get(u, set()):
                if d in dirty:
                    indeg[u] += 1

        ready = deque(sorted(u for u, deg in indeg.items() if deg == 0))
        order: list[str] = []
        while ready:
            u = ready.popleft()
            order.append(u)
            for nxt in self._rdeps.get(u, set()):
                if nxt in indeg:
                    indeg[nxt] -= 1
                    if indeg[nxt] == 0:
                        ready.append(nxt)

        cyc = dirty - set(order)
        for u in cyc:
            self._vals[u] = "#CYCLE!"

        for u in order:
            rval = self._raw.get(u, 0.0)
            if isinstance(rval, float):
                self._vals[u] = rval
            else:
                self._recalcs += 1
                self._vals[u] = self._eval_formula(rval[1:])

    def _eval_formula(self, expr: str) -> float | str:
        toks = [(m.lastgroup, m.group(m.lastgroup)) for m in _TOK_RE.finditer(expr) if m.lastgroup]
        toks.append(("EOF", ""))
        pos = [0]

        def peek():
            return toks[pos[0]]

        def eat():
            t = toks[pos[0]]
            pos[0] += 1
            return t

        def parse_add() -> float | str:
            v = parse_mul()
            while peek()[0] == "OP" and peek()[1] in ("+", "-"):
                op = eat()[1]
                r = parse_mul()
                if isinstance(v, str):
                    return v
                if isinstance(r, str):
                    return r
                v = v + r if op == "+" else v - r
            return v

        def parse_mul() -> float | str:
            v = parse_unary()
            while peek()[0] == "OP" and peek()[1] in ("*", "/"):
                op = eat()[1]
                r = parse_unary()
                if isinstance(v, str):
                    return v
                if isinstance(r, str):
                    return r
                if op == "*":
                    v = v * r
                else:
                    if r == 0.0:
                        return "#DIV/0!"
                    v = v / r
            return v

        def parse_unary() -> float | str:
            if peek() == ("OP", "-"):
                eat()
                v = parse_unary()
                return v if isinstance(v, str) else -v
            return parse_atom()

        def parse_atom() -> float | str:
            k, val = peek()
            if k == "NUM":
                eat()
                return float(val)
            if k == "OP" and val == "(":
                eat()
                v = parse_add()
                eat()
                return v
            if k == "ID":
                eat()
                u = val.upper()
                if peek() == ("OP", "("):
                    eat()
                    vals: list[float] = []
                    err: str | None = None
                    while peek() != ("OP", ")"):
                        if peek()[0] == "RANGE":
                            rng = eat()[1]
                            for cell_id in _expand_range(rng):
                                cv = self.get_value(cell_id)
                                if isinstance(cv, str) and err is None:
                                    err = cv
                                elif isinstance(cv, (int, float)):
                                    vals.append(float(cv))
                        else:
                            av = parse_add()
                            if isinstance(av, str) and err is None:
                                err = av
                            elif isinstance(av, (int, float)):
                                vals.append(float(av))
                        if peek() == ("OP", ","):
                            eat()
                    eat()
                    if err is not None:
                        return err
                    if not vals:
                        return 0.0
                    if u == "SUM": return sum(vals)
                    if u == "AVG": return sum(vals) / len(vals)
                    if u == "MIN": return min(vals)
                    if u == "MAX": return max(vals)
                    return "#ERR!"
                return self.get_value(u)
            return "#ERR!"

        return parse_add()
