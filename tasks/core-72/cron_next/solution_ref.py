from datetime import datetime, timedelta


def _parse_field(field: str, lo: int, hi: int) -> set[int]:
    if not field:
        raise ValueError("empty cron field")
    vals: set[int] = set()
    for part in field.split(","):
        if not part:
            raise ValueError(f"empty item in '{field}'")
        if "/" in part:
            pieces = part.split("/")
            if len(pieces) != 2 or not pieces[1].isdigit():
                raise ValueError(f"invalid step in '{part}'")
            step = int(pieces[1])
            if step <= 0:
                raise ValueError("step must be >= 1")
            base = pieces[0]
        else:
            step = 1
            base = part

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            bounds = base.split("-")
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f"invalid range '{base}'")
            start, end = int(bounds[0]), int(bounds[1])
            if start > end or start < lo or end > hi:
                raise ValueError(f"range out of bounds '{base}'")
        else:
            if not base.isdigit():
                raise ValueError(f"invalid integer '{base}'")
            v = int(base)
            if v < lo or v > hi:
                raise ValueError(f"value out of bounds '{base}'")
            if "/" in part:
                raise ValueError(f"step not allowed on single int '{part}'")
            start, end = v, v

        for x in range(start, end + 1, step):
            vals.add(x)
    if not vals:
        raise ValueError(f"field '{field}' matched no values")
    return vals


def next_fire(expr: str, after: datetime) -> datetime:
    fields = expr.strip().split()
    if len(fields) != 5:
        raise ValueError("cron expression must have exactly 5 fields")

    minutes = sorted(_parse_field(fields[0], 0, 59))
    hours = sorted(_parse_field(fields[1], 0, 23))
    doms = _parse_field(fields[2], 1, 31)
    months = sorted(_parse_field(fields[3], 1, 12))
    dows = _parse_field(fields[4], 0, 6)

    dom_wild = fields[2] == "*"
    dow_wild = fields[4] == "*"

    cur = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    max_year = cur.year + 5

    while cur.year <= max_year:
        if cur.month not in months:
            nxt_months = [m for m in months if m > cur.month]
            if nxt_months:
                cur = cur.replace(month=nxt_months[0], day=1, hour=0, minute=0)
            else:
                cur = cur.replace(year=cur.year + 1, month=months[0], day=1, hour=0, minute=0)
            continue

        cron_dow = (cur.weekday() + 1) % 7
        if not dom_wild and not dow_wild:
            day_ok = (cur.day in doms) or (cron_dow in dows)
        else:
            day_ok = (cur.day in doms) and (cron_dow in dows)

        if not day_ok:
            cur = (cur + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        if cur.hour not in hours:
            nxt_hours = [h for h in hours if h > cur.hour]
            if nxt_hours:
                cur = cur.replace(hour=nxt_hours[0], minute=0)
            else:
                cur = (cur + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        nxt_mins = [m for m in minutes if m >= cur.minute]
        if nxt_mins:
            return cur.replace(minute=nxt_mins[0])
        cur = (cur + timedelta(hours=1)).replace(minute=0)

    raise ValueError(f"no valid fire time found for '{expr}'")
