def myers_diff(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    n, m = len(a), len(b)
    if n == 0:
        return [("insert", x) for x in b]
    if m == 0:
        return [("delete", x) for x in a]
    max_d = n + m
    v: dict[int, int] = {1: 0}
    trace: list[dict[int, int]] = []
    found_d = 0
    for d in range(max_d + 1):
        trace.append(dict(v))
        for k in range(-d, d + 1, 2):
            if k == -d or (k != d and v.get(k - 1, -1) < v.get(k + 1, -1)):
                x = v.get(k + 1, 0)
            else:
                x = v.get(k - 1, 0) + 1
            y = x - k
            while x < n and y < m and a[x] == b[y]:
                x += 1
                y += 1
            v[k] = x
            if x >= n and y >= m:
                found_d = d
                break
        else:
            continue
        break

    # Backtrack
    x, y = n, m
    ops: list[tuple[str, str]] = []
    for d in range(found_d, 0, -1):
        prev_v = trace[d]
        k = x - y
        if k == -d or (k != d and prev_v.get(k - 1, -1) < prev_v.get(k + 1, -1)):
            prev_k = k + 1
        else:
            prev_k = k - 1
        prev_x = prev_v.get(prev_k, 0)
        prev_y = prev_x - prev_k
        while x > prev_x and y > prev_y:
            ops.append(("equal", a[x - 1]))
            x -= 1
            y -= 1
        if x == prev_x:
            ops.append(("insert", b[y - 1]))
            y -= 1
        else:
            ops.append(("delete", a[x - 1]))
            x -= 1
    while x > 0 and y > 0:
        ops.append(("equal", a[x - 1]))
        x -= 1
        y -= 1
    ops.reverse()
    return ops


def apply_diff(a: list[str], script: list[tuple[str, str]]) -> list[str]:
    out: list[str] = []
    idx = 0
    for op, val in script:
        if op == "equal":
            if idx >= len(a) or a[idx] != val:
                raise ValueError("Equal mismatch")
            out.append(val)
            idx += 1
        elif op == "delete":
            if idx >= len(a) or a[idx] != val:
                raise ValueError("Delete mismatch")
            idx += 1
        elif op == "insert":
            out.append(val)
        else:
            raise ValueError(f"Unknown op: {op}")
    if idx != len(a):
        raise ValueError("Source not fully consumed")
    return out
