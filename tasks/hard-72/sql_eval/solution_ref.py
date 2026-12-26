import re


def _split_top(text: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_str = False
    for ch in text:
        if ch == "'":
            in_str = not in_str
            cur.append(ch)
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if depth == 0 and ch == sep:
                parts.append("".join(cur).strip())
                cur = []
                continue
            cur.append(ch)
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return parts


def _get_col(row: dict, col: str):
    c = col.strip()
    if c in row:
        return row[c]
    if "." in c:
        short = c.split(".", 1)[1]
        if short in row:
            return row[short]
    for k, v in row.items():
        if k.endswith("." + c):
            return v
    return None


def _parse_val(tok: str, row: dict):
    s = tok.strip()
    if s.startswith("'") and s.endswith("'"):
        return s[1:-1]
    if s.upper() == "NULL":
        return None
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    return _get_col(row, s)


def _eval_cond(expr: str, row: dict) -> bool:
    # Split OR at top level
    or_parts = re.split(r"\s+OR\s+", expr, flags=re.IGNORECASE)
    if len(or_parts) > 1:
        return any(_eval_cond(p, row) for p in or_parts)
    and_parts = re.split(r"\s+AND\s+", expr, flags=re.IGNORECASE)
    if len(and_parts) > 1:
        return all(_eval_cond(p, row) for p in and_parts)
    s = expr.strip()
    m_not_null = re.match(r"^(.+?)\s+IS\s+NOT\s+NULL$", s, flags=re.IGNORECASE)
    if m_not_null:
        return _parse_val(m_not_null.group(1), row) is not None
    m_null = re.match(r"^(.+?)\s+IS\s+NULL$", s, flags=re.IGNORECASE)
    if m_null:
        return _parse_val(m_null.group(1), row) is None
    m_cmp = re.match(r"^(.+?)\s*(<=|>=|!=|=|<|>)\s*(.+)$", s)
    if not m_cmp:
        raise ValueError(f"Bad condition: {s}")
    a = _parse_val(m_cmp.group(1), row)
    op = m_cmp.group(2)
    b = _parse_val(m_cmp.group(3), row)
    if a is None or b is None:
        return False
    if op == "=": return a == b
    if op == "!=": return a != b
    if op == "<": return a < b
    if op == "<=": return a <= b
    if op == ">": return a > b
    if op == ">=": return a >= b
    return False


_AGG_RE = re.compile(r"^(COUNT|SUM|AVG|MIN|MAX)\((.+)\)$", flags=re.IGNORECASE)


def _eval_agg(expr: str, grp: list[dict]):
    m = _AGG_RE.match(expr.strip())
    if not m:
        return _get_col(grp[0], expr)
    fn = m.group(1).upper()
    arg = m.group(2).strip()
    if fn == "COUNT":
        if arg == "*":
            return len(grp)
        return sum(1 for r in grp if _get_col(r, arg) is not None)
    vals = [_get_col(r, arg) for r in grp if _get_col(r, arg) is not None]
    if not vals:
        return None
    if fn == "SUM": return sum(vals)
    if fn == "AVG": return sum(vals) / len(vals)
    if fn == "MIN": return min(vals)
    if fn == "MAX": return max(vals)
    return None


def run_sql(query: str, tables: dict[str, list[dict]]) -> list[dict]:
    q = " ".join(query.strip().rstrip(";").split())
    kw_pat = re.compile(
        r"\b(SELECT|FROM|INNER JOIN|LEFT JOIN|JOIN|WHERE|GROUP BY|HAVING|ORDER BY|LIMIT|OFFSET)\b",
        flags=re.IGNORECASE,
    )
    matches = list(kw_pat.finditer(q))
    clauses: dict[str, str] = {}
    join_info: tuple[str, str] | None = None
    for idx, m in enumerate(matches):
        kw = m.group(1).upper()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(q)
        body = q[start:end].strip()
        if kw in ("INNER JOIN", "LEFT JOIN", "JOIN"):
            join_info = ("LEFT" if kw == "LEFT JOIN" else "INNER", body)
        else:
            clauses[kw] = body

    base_table = clauses["FROM"]
    rows: list[dict] = []
    for r in tables[base_table]:
        row = dict(r)
        for k, v in r.items():
            row[f"{base_table}.{k}"] = v
        rows.append(row)

    if join_info is not None:
        jtype, jbody = join_info
        jm = re.match(r"^(\S+)\s+ON\s+(\S+)\s*=\s*(\S+)$", jbody, flags=re.IGNORECASE)
        if not jm:
            raise ValueError(f"Bad JOIN: {jbody}")
        rtbl, lcol, rcol = jm.group(1), jm.group(2), jm.group(3)
        rrows = tables[rtbl]
        rkeys = list(rrows[0].keys()) if rrows else []
        joined: list[dict] = []
        for lr in rows:
            matched = False
            lv = _get_col(lr, lcol)
            for rr in rrows:
                rr_qual = dict(rr)
                for k, v in rr.items():
                    rr_qual[f"{rtbl}.{k}"] = v
                rv = _get_col(rr_qual, rcol)
                if lv is not None and lv == rv:
                    merged = dict(lr)
                    for k, v in rr.items():
                        if k not in merged:
                            merged[k] = v
                        merged[f"{rtbl}.{k}"] = v
                    joined.append(merged)
                    matched = True
            if not matched and jtype == "LEFT":
                merged = dict(lr)
                for k in rkeys:
                    if k not in merged:
                        merged[k] = None
                    merged[f"{rtbl}.{k}"] = None
                joined.append(merged)
        rows = joined

    if "WHERE" in clauses:
        rows = [r for r in rows if _eval_cond(clauses["WHERE"], r)]

    sel_items: list[tuple[str, str]] = []
    for raw in _split_top(clauses["SELECT"]):
        am = re.match(r"^(.+?)\s+AS\s+(\S+)$", raw, flags=re.IGNORECASE)
        if am:
            sel_items.append((am.group(1).strip(), am.group(2).strip()))
        else:
            sel_items.append((raw.strip(), raw.strip()))

    has_agg = any(_AGG_RE.match(expr) for expr, _ in sel_items) or "GROUP BY" in clauses
    if has_agg:
        gb_cols = _split_top(clauses["GROUP BY"]) if "GROUP BY" in clauses else []
        groups: dict[tuple, list[dict]] = {}
        for r in rows:
            key = tuple(_get_col(r, c) for c in gb_cols)
            groups.setdefault(key, []).append(r)
        if not groups and not gb_cols:
            groups[()] = []
        out_rows: list[dict] = []
        for grp in groups.values():
            rec: dict = {}
            for expr, alias in sel_items:
                val = _eval_agg(expr, grp) if grp else (0 if expr.upper().startswith("COUNT") else None)
                rec[alias] = val
                rec[expr] = val
            if "HAVING" in clauses:
                if not _eval_cond(clauses["HAVING"], rec):
                    continue
            out_rows.append({alias: rec[alias] for _, alias in sel_items})
    else:
        out_rows = []
        for r in rows:
            if len(sel_items) == 1 and sel_items[0][0] == "*":
                out_rows.append({k: v for k, v in r.items() if "." not in k})
            else:
                out_rows.append({alias: _get_col(r, expr) for expr, alias in sel_items})

    if "ORDER BY" in clauses:
        order_specs = _split_top(clauses["ORDER BY"])
        for spec in reversed(order_specs):
            parts = spec.split()
            col = parts[0]
            desc = len(parts) > 1 and parts[1].upper() == "DESC"
            out_rows.sort(
                key=lambda r, c=col: (r.get(c) is None, r.get(c) if r.get(c) is not None else 0),
                reverse=desc,
            )

    offset = int(clauses["OFFSET"]) if "OFFSET" in clauses else 0
    if offset:
        out_rows = out_rows[offset:]
    if "LIMIT" in clauses:
        out_rows = out_rows[: int(clauses["LIMIT"])]
    return out_rows
