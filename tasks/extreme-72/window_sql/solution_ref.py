from functools import cmp_to_key


def _make_order_key(order_by: list[tuple[str, str]]):
    def cmp(a: tuple[int, dict], b: tuple[int, dict]) -> int:
        ra, rb = a[1], b[1]
        for col, direction in order_by:
            va, vb = ra.get(col), rb.get(col)
            if va == vb:
                continue
            if va is None:
                res = 1
            elif vb is None:
                res = -1
            else:
                res = -1 if va < vb else 1
            return -res if direction.upper() == "DESC" else res
        return -1 if a[0] < b[0] else (1 if a[0] > b[0] else 0)

    return cmp_to_key(cmp)


def eval_window_query(rows: list[dict], specs: list[dict]) -> list[dict]:
    out = [dict(r) for r in rows]
    for spec in specs:
        alias = spec["as"]
        func = spec["func"].upper()
        col = spec.get("col")
        offset = int(spec.get("offset", 1))
        default = spec.get("default", None)
        part_by = spec.get("partition_by") or []
        order_by = spec.get("order_by") or []
        frame = spec.get("frame", None)

        parts: dict[tuple, list[tuple[int, dict]]] = {}
        for idx, r in enumerate(rows):
            pkey = tuple(r.get(c) for c in part_by)
            parts.setdefault(pkey, []).append((idx, r))

        for items in parts.values():
            if order_by:
                items.sort(key=_make_order_key(order_by))
            m = len(items)

            if func == "ROW_NUMBER":
                for pos, (orig_i, _) in enumerate(items):
                    out[orig_i][alias] = pos + 1

            elif func in ("RANK", "DENSE_RANK"):
                prev_key = None
                rank = 0
                dense = 0
                for pos, (orig_i, r) in enumerate(items):
                    okey = tuple(r.get(c) for c, _ in order_by)
                    if pos == 0 or okey != prev_key:
                        rank = pos + 1
                        dense += 1
                        prev_key = okey
                    out[orig_i][alias] = rank if func == "RANK" else dense

            elif func == "LAG":
                for pos, (orig_i, _) in enumerate(items):
                    src = pos - offset
                    out[orig_i][alias] = items[src][1].get(col) if 0 <= src < m else default

            elif func == "LEAD":
                for pos, (orig_i, _) in enumerate(items):
                    src = pos + offset
                    out[orig_i][alias] = items[src][1].get(col) if 0 <= src < m else default

            elif func in ("SUM", "AVG"):
                if frame is None:
                    lo_rel, hi_rel = (None, 0) if order_by else (None, None)
                else:
                    lo_rel, hi_rel = frame
                for pos, (orig_i, _) in enumerate(items):
                    lo = 0 if lo_rel is None else max(0, pos + lo_rel)
                    hi = (m - 1) if hi_rel is None else min(m - 1, pos + hi_rel)
                    vals = [
                        items[j][1].get(col)
                        for j in range(lo, hi + 1)
                        if lo <= hi and items[j][1].get(col) is not None
                    ]
                    if not vals:
                        out[orig_i][alias] = None
                    elif func == "SUM":
                        out[orig_i][alias] = sum(vals)
                    else:
                        out[orig_i][alias] = sum(vals) / len(vals)
            else:
                raise ValueError(f"Unsupported window func: {func}")

    return out
