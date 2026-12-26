import re


def _parse_nth(arg: str) -> tuple[int, int]:
    s = arg.strip().lower().replace(" ", "")
    if s == "odd":
        return 2, 1
    if s == "even":
        return 2, 0
    if "n" not in s:
        return 0, int(s)
    m = re.match(r"^([+-]?\d*)n([+-]\d+)?$", s)
    if not m:
        raise ValueError(f"Bad nth-child: {arg}")
    a_str, b_str = m.group(1), m.group(2)
    a = 1 if a_str in ("", "+") else (-1 if a_str == "-" else int(a_str))
    b = int(b_str) if b_str else 0
    return a, b


def _match_nth(pos1: int, a: int, b: int) -> bool:
    if a == 0:
        return pos1 == b
    diff = pos1 - b
    return diff % a == 0 and (diff // a) >= 0


def _parse_compound(raw: str) -> list[tuple]:
    parts: list[tuple] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "*":
            parts.append(("univ",))
            i += 1
        elif ch == "#":
            m = re.match(r"#([A-Za-z0-9_-]+)", raw[i:])
            assert m
            parts.append(("id", m.group(1)))
            i += len(m.group(0))
        elif ch == ".":
            m = re.match(r"\.([A-Za-z0-9_-]+)", raw[i:])
            assert m
            parts.append(("cls", m.group(1)))
            i += len(m.group(0))
        elif ch == "[":
            end = raw.index("]", i)
            inner = raw[i + 1 : end].strip()
            m = re.match(r'^([A-Za-z0-9_-]+)(?:(\^=|\$=|\*=|=)["\']?([^"\']*)["\']?)?$', inner)
            assert m
            parts.append(("attr", m.group(1), m.group(2), m.group(3)))
            i = end + 1
        elif ch == ":":
            m = re.match(r":([A-Za-z-]+)(?:\(([^)]*)\))?", raw[i:])
            assert m
            pname, parg = m.group(1), m.group(2)
            if pname == "not":
                parts.append(("not", _parse_compound(parg or "")))
            else:
                parts.append(("pseudo", pname, parg))
            i += len(m.group(0))
        else:
            m = re.match(r"([A-Za-z][A-Za-z0-9_-]*)", raw[i:])
            assert m
            parts.append(("tag", m.group(1).lower()))
            i += len(m.group(0))
    return parts


def _parse_complex(sel: str) -> list[tuple[str | None, list[tuple]]]:
    # Tokenize into compound selectors and combinators (' ', '>', '+', '~')
    tokens: list[str] = []
    cur: list[str] = []
    depth = 0
    in_br = False
    i = 0
    s = sel.strip()
    while i < len(s):
        ch = s[i]
        if ch == "[":
            in_br = True
            cur.append(ch)
        elif ch == "]":
            in_br = False
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            cur.append(ch)
        elif depth == 0 and not in_br and ch in ">+~ ":
            if cur:
                tokens.append("".join(cur))
                cur = []
            if ch != " ":
                if tokens and tokens[-1] == " ":
                    tokens.pop()
                tokens.append(ch)
            else:
                if tokens and tokens[-1] not in (">", "+", "~", " "):
                    tokens.append(" ")
        else:
            cur.append(ch)
        i += 1
    if cur:
        tokens.append("".join(cur))

    chain: list[tuple[str | None, list[tuple]]] = []
    comb: str | None = None
    for tok in tokens:
        if tok in (">", "+", "~", " "):
            comb = tok
        else:
            chain.append((comb, _parse_compound(tok)))
            comb = None
    return chain


def _match_compound(node: dict, parts: list[tuple], parent: dict | None, idx: int) -> bool:
    for p in parts:
        kind = p[0]
        if kind == "univ":
            continue
        elif kind == "tag":
            if (node.get("tag") or "").lower() != p[1]:
                return False
        elif kind == "id":
            if node.get("id") != p[1]:
                return False
        elif kind == "cls":
            if p[1] not in (node.get("classes") or []):
                return False
        elif kind == "attr":
            _, name, op, val = p
            attrs = node.get("attrs") or {}
            if name not in attrs:
                return False
            av = str(attrs[name])
            if op == "=" and av != val: return False
            if op == "^=" and not av.startswith(val): return False
            if op == "$=" and not av.endswith(val): return False
            if op == "*=" and val not in av: return False
        elif kind == "not":
            if _match_compound(node, p[1], parent, idx):
                return False
        elif kind == "pseudo":
            _, pname, parg = p
            sibs = parent.get("children", []) if parent else [node]
            if pname == "first-child":
                if idx != 0: return False
            elif pname == "last-child":
                if idx != len(sibs) - 1: return False
            elif pname == "nth-child":
                a, b = _parse_nth(parg or "")
                if not _match_nth(idx + 1, a, b): return False
    return True


def query_selector_all(root: dict, selector: str) -> list[dict]:
    # Build parent/index map via pre-order DFS
    order: list[dict] = []
    parent_of: dict[int, dict | None] = {}
    index_of: dict[int, int] = {}

    def walk(node: dict, parent: dict | None, idx: int) -> None:
        nid = id(node)
        order.append(node)
        parent_of[nid] = parent
        index_of[nid] = idx
        for ci, ch in enumerate(node.get("children") or []):
            walk(ch, node, ci)

    walk(root, None, 0)

    chains = [_parse_complex(part) for part in selector.split(",") if part.strip()]

    def match_chain(node: dict, chain: list[tuple[str | None, list[tuple]]], ci: int) -> bool:
        comb, comp = chain[ci]
        p = parent_of[id(node)]
        idx = index_of[id(node)]
        if not _match_compound(node, comp, p, idx):
            return False
        if ci == 0:
            return True
        if comb == ">":
            return p is not None and match_chain(p, chain, ci - 1)
        if comb == " ":
            anc = p
            while anc is not None:
                if match_chain(anc, chain, ci - 1):
                    return True
                anc = parent_of[id(anc)]
            return False
        if comb == "+":
            if p is None or idx == 0:
                return False
            prev_sib = p["children"][idx - 1]
            return match_chain(prev_sib, chain, ci - 1)
        if comb == "~":
            if p is None:
                return False
            for j in range(idx - 1, -1, -1):
                if match_chain(p["children"][j], chain, ci - 1):
                    return True
            return False
        return False

    res: list[dict] = []
    for node in order:
        if any(match_chain(node, ch, len(ch) - 1) for ch in chains):
            res.append(node)
    return res


def selector_specificity(selector: str) -> tuple[int, int, int]:
    chain = _parse_complex(selector)
    a = b = c = 0

    def add_parts(parts: list[tuple]) -> None:
        nonlocal a, b, c
        for p in parts:
            k = p[0]
            if k == "id": a += 1
            elif k in ("cls", "attr", "pseudo"): b += 1
            elif k == "tag": c += 1
            elif k == "not": add_parts(p[1])

    for _, comp in chain:
        add_parts(comp)
    return (a, b, c)
