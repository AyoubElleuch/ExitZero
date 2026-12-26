import re

_ALIGN_RE = re.compile(r"^:?-{3,}:?$")


def _split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
        elif s[i] == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
        else:
            buf.append(s[i])
            i += 1
    cells.append("".join(buf).strip())
    return cells


def parse_md_table(text: str) -> dict[str, object]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError("markdown table requires header and separator rows")
    headers = _split_row(lines[0])
    sep = _split_row(lines[1])
    if len(sep) != len(headers):
        raise ValueError("separator column count mismatch")

    alignments: list[str] = []
    for cell in sep:
        if not _ALIGN_RE.match(cell):
            raise ValueError(f"invalid alignment cell: {cell!r}")
        left = cell.startswith(":")
        right = cell.endswith(":")
        if left and right:
            alignments.append("center")
        elif right:
            alignments.append("right")
        else:
            alignments.append("left")

    cols = len(headers)
    rows: list[list[str]] = []
    for ln in lines[2:]:
        cells = _split_row(ln)
        if len(cells) < cols:
            cells.extend([""] * (cols - len(cells)))
        elif len(cells) > cols:
            cells = cells[:cols]
        rows.append(cells)

    return {"headers": headers, "alignments": alignments, "rows": rows}
