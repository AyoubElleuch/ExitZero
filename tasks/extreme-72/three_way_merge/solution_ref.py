def _lcs_matches(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        ai = a[i]
        row = dp[i]
        nxt = dp[i + 1]
        for j in range(m - 1, -1, -1):
            if ai == b[j]:
                row[j] = nxt[j + 1] + 1
            else:
                row[j] = nxt[j] if nxt[j] >= row[j + 1] else row[j + 1]
    matches: list[tuple[int, int]] = []
    i = j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            matches.append((i, j))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return matches


def _to_regions(base: list[str], side: list[str]) -> list[tuple[int, int, int, int, bool]]:
    # List of (b0, b1, s0, s1, is_match)
    matches = _lcs_matches(base, side)
    out: list[tuple[int, int, int, int, bool]] = []
    bi = si = 0
    for mb, ms in matches:
        if bi < mb or si < ms:
            out.append((bi, mb, si, ms, False))
        if out and out[-1][4] and out[-1][1] == mb and out[-1][3] == ms:
            prev = out[-1]
            out[-1] = (prev[0], mb + 1, prev[2], ms + 1, True)
        else:
            out.append((mb, mb + 1, ms, ms + 1, True))
        bi, si = mb + 1, ms + 1
    if bi < len(base) or si < len(side):
        out.append((bi, len(base), si, len(side), False))
    return out


def merge3(base: list[str], ours: list[str], theirs: list[str]) -> tuple[bool, list[str]]:
    om = dict(_lcs_matches(base, ours))
    tm = dict(_lcs_matches(base, theirs))

    # Sync points: base indices matched in BOTH ours and theirs
    syncs: list[tuple[int, int, int]] = []
    for bi in range(len(base)):
        if bi in om and bi in tm:
            syncs.append((bi, om[bi], tm[bi]))
    syncs.append((len(base), len(ours), len(theirs)))

    merged: list[str] = []
    clean = True
    pb = po = pt = 0

    for sb, so, st in syncs:
        b_seg = base[pb:sb]
        o_seg = ours[po:so]
        t_seg = theirs[pt:st]
        if o_seg == t_seg:
            merged.extend(o_seg)
        elif o_seg == b_seg:
            merged.extend(t_seg)
        elif t_seg == b_seg:
            merged.extend(o_seg)
        else:
            clean = False
            merged.append("<<<<<<< ours")
            merged.extend(o_seg)
            merged.append("=======")
            merged.extend(t_seg)
            merged.append(">>>>>>> theirs")
        if sb < len(base):
            merged.append(base[sb])
        pb, po, pt = sb + 1, so + 1, st + 1

    return clean, merged
