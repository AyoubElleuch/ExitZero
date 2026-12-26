def _parse_rx(pat: str):
    n = len(pat)
    i = [0]
    gcount = [0]

    def parse_alt():
        seq = parse_seq()
        alts = [seq]
        while i[0] < n and pat[i[0]] == "|":
            i[0] += 1
            alts.append(parse_seq())
        return alts[0] if len(alts) == 1 else ("alt", alts)

    def parse_seq():
        items = []
        while i[0] < n and pat[i[0]] not in ")|":
            items.append(parse_quant())
        return ("seq", items)

    def parse_quant():
        atom = parse_atom()
        if i[0] < n and pat[i[0]] in "*+?":
            q = pat[i[0]]
            i[0] += 1
            lazy = False
            if i[0] < n and pat[i[0]] == "?":
                lazy = True
                i[0] += 1
            lo = 1 if q == "+" else 0
            hi = 1 if q == "?" else None
            return ("rep", atom, lo, hi, lazy)
        return atom

    def parse_atom():
        ch = pat[i[0]]
        if ch == "(":
            i[0] += 1
            if pat[i[0] : i[0] + 2] == "?:":
                i[0] += 2
                inner = parse_alt()
                i[0] += 1
                return inner
            if pat[i[0] : i[0] + 2] == "?=":
                i[0] += 2
                inner = parse_alt()
                i[0] += 1
                return ("la", True, inner)
            if pat[i[0] : i[0] + 2] == "?!":
                i[0] += 2
                inner = parse_alt()
                i[0] += 1
                return ("la", False, inner)
            gcount[0] += 1
            gid = gcount[0]
            inner = parse_alt()
            i[0] += 1
            return ("grp", gid, inner)
        if ch == "\\":
            i[0] += 1
            nxt = pat[i[0]]
            i[0] += 1
            if "1" <= nxt <= "9":
                return ("bref", int(nxt))
            if nxt == "d":
                return ("cls", "d")
            if nxt == "w":
                return ("cls", "w")
            return ("lit", nxt)
        if ch == ".":
            i[0] += 1
            return ("any",)
        i[0] += 1
        return ("lit", ch)

    ast = parse_alt()
    return ast, gcount[0]


def rx_match(pattern: str, text: str) -> list[str | None] | None:
    ast, ngroups = _parse_rx(pattern)
    n = len(text)

    def run(node, pos: int, caps: tuple[str | None, ...], cont):
        tag = node[0]
        if tag == "lit":
            if pos < n and text[pos] == node[1]:
                return cont(pos + 1, caps)
            return None
        if tag == "any":
            if pos < n and text[pos] != "\n":
                return cont(pos + 1, caps)
            return None
        if tag == "cls":
            if pos < n:
                c = text[pos]
                ok = ("0" <= c <= "9") if node[1] == "d" else (c.isalnum() or c == "_")
                if ok:
                    return cont(pos + 1, caps)
            return None
        if tag == "bref":
            val = caps[node[1]]
            if val is None:
                return None
            if text.startswith(val, pos):
                return cont(pos + len(val), caps)
            return None
        if tag == "seq":
            items = node[1]

            def step(idx: int, p: int, cs: tuple[str | None, ...]):
                if idx == len(items):
                    return cont(p, cs)
                return run(items[idx], p, cs, lambda np, ncs: step(idx + 1, np, ncs))

            return step(0, pos, caps)
        if tag == "alt":
            for br in node[1]:
                res = run(br, pos, caps, cont)
                if res is not None:
                    return res
            return None
        if tag == "grp":
            gid, inner = node[1], node[2]

            def after(np: int, ncs: tuple[str | None, ...]):
                lst = list(ncs)
                lst[gid] = text[pos:np]
                return cont(np, tuple(lst))

            return run(inner, pos, caps, after)
        if tag == "la":
            positive, inner = node[1], node[2]
            matched = run(inner, pos, caps, lambda np, ncs: (np, ncs))
            if positive:
                if matched is not None:
                    return cont(pos, matched[1])
                return None
            else:
                if matched is None:
                    return cont(pos, caps)
                return None
        if tag == "rep":
            atom, lo, hi, lazy = node[1], node[2], node[3], node[4]

            def rep_step(count: int, p: int, cs: tuple[str | None, ...]):
                if lazy:
                    if count >= lo:
                        res = cont(p, cs)
                        if res is not None:
                            return res
                    if hi is None or count < hi:
                        return run(
                            atom,
                            p,
                            cs,
                            lambda np, ncs: (
                                rep_step(count + 1, np, ncs)
                                if (np > p or count < lo)
                                else None
                            ),
                        )
                    return None
                else:
                    if hi is None or count < hi:
                        res = run(
                            atom,
                            p,
                            cs,
                            lambda np, ncs: (
                                rep_step(count + 1, np, ncs)
                                if (np > p or count < lo)
                                else None
                            ),
                        )
                        if res is not None:
                            return res
                    if count >= lo:
                        return cont(p, cs)
                    return None

            return rep_step(0, pos, caps)
        return None

    init_caps: tuple[str | None, ...] = tuple([None] * (ngroups + 1))
    res = run(ast, 0, init_caps, lambda p, cs: cs if p == n else None)
    if res is None:
        return None
    out = list(res)
    out[0] = text
    return out
