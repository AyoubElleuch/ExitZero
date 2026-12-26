def solve_sat(clauses: list[list[int]]) -> dict[int, bool] | None:
    all_vars = {abs(lit) for c in clauses for lit in c}
    norm = [list(set(c)) for c in clauses]

    def simplify(cls: list[list[int]], lit: int) -> list[list[int]] | None:
        out: list[list[int]] = []
        neg = -lit
        for c in cls:
            if lit in c:
                continue
            if neg in c:
                nc = [x for x in c if x != neg]
                if not nc:
                    return None
                out.append(nc)
            else:
                out.append(c)
        return out

    def dpll(cls: list[list[int]], assign: dict[int, bool]) -> dict[int, bool] | None:
        # Unit propagation
        while True:
            unit = None
            for c in cls:
                if not c:
                    return None
                if len(c) == 1:
                    unit = c[0]
                    break
            if unit is None:
                break
            assign = dict(assign)
            assign[abs(unit)] = unit > 0
            nxt = simplify(cls, unit)
            if nxt is None:
                return None
            cls = nxt

        if not cls:
            for v in all_vars:
                assign.setdefault(v, False)
            return assign

        # Pure literal elimination
        pos: set[int] = set()
        neg: set[int] = set()
        for c in cls:
            for lit in c:
                if lit > 0:
                    pos.add(lit)
                else:
                    neg.add(-lit)
        pure = (pos - neg) | (neg - pos)
        if pure:
            assign = dict(assign)
            for v in pure:
                lit = v if v in pos else -v
                assign[v] = lit > 0
                nxt = simplify(cls, lit)
                if nxt is None:
                    return None
                cls = nxt
            return dpll(cls, assign)

        # Pick variable from shortest clause
        shortest = min(cls, key=len)
        var = abs(shortest[0])
        for val in (True, False):
            lit = var if val else -var
            nxt = simplify(cls, lit)
            if nxt is not None:
                a2 = dict(assign)
                a2[var] = val
                res = dpll(nxt, a2)
                if res is not None:
                    return res
        return None

    return dpll(norm, {})
