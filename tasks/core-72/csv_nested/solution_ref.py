import csv


def _set_nested(target: dict[str, object], parts: list[str], value: str) -> None:
    cur: dict[str, object] = target
    for p in parts[:-1]:
        existing = cur.get(p)
        if existing is None:
            nxt: dict[str, object] = {}
            cur[p] = nxt
            cur = nxt
        elif isinstance(existing, dict):
            cur = existing
        else:
            raise ValueError(f"Path conflict at segment '{p}'")
    last = parts[-1]
    if last in cur and isinstance(cur[last], dict):
        raise ValueError(f"Path conflict at leaf '{last}'")
    cur[last] = value


def parse_csv_nested(text: str) -> list[dict[str, object]]:
    rows = [r for r in csv.reader(text.splitlines(keepends=True)) if len(r) > 0]
    if len(rows) <= 1:
        return []
    headers = rows[0]
    header_parts = [h.split(".") for h in headers]
    out: list[dict[str, object]] = []
    for row in rows[1:]:
        obj: dict[str, object] = {}
        for idx, parts in enumerate(header_parts):
            val = row[idx] if idx < len(row) else ""
            _set_nested(obj, parts, val)
        out.append(obj)
    return out
