def _validate(intervals: list[tuple[int, int]]) -> None:
    for s, e in intervals:
        if s > e:
            raise ValueError(f"invalid interval ({s}, {e})")


def merge_intervals(intervals: list[tuple[int, int]], touch: bool = True) -> list[tuple[int, int]]:
    _validate(intervals)
    if not intervals:
        return []
    ordered = sorted(intervals)
    out: list[tuple[int, int]] = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = out[-1]
        if (s <= pe) if touch else (s < pe):
            out[-1] = (ps, max(pe, e))
        else:
            out.append((s, e))
    return out


def subtract_intervals(
    base: list[tuple[int, int]],
    cuts: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    _validate(base)
    _validate(cuts)
    merged_base = [(s, e) for s, e in merge_intervals(base, touch=True) if s < e]
    if not merged_base:
        return []
    merged_cuts = [(s, e) for s, e in merge_intervals(cuts, touch=True) if s < e]
    if not merged_cuts:
        return merged_base

    result: list[tuple[int, int]] = []
    for bs, be in merged_base:
        cur = bs
        for cs, ce in merged_cuts:
            if ce <= cur:
                continue
            if cs >= be:
                break
            if cs > cur:
                result.append((cur, cs))
            cur = max(cur, ce)
            if cur >= be:
                break
        if cur < be:
            result.append((cur, be))
    return result
