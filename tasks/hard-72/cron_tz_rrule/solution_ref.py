from datetime import datetime, timedelta

WD_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _parse_until(val: str) -> datetime:
    val = val.rstrip("Z")
    if "T" in val:
        return datetime.strptime(val, "%Y%m%dT%H%M%S")
    d = datetime.strptime(val, "%Y%m%d")
    return d.replace(hour=23, minute=59, second=59)


def _month_days(year: int, month: int) -> int:
    nxt = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return (nxt - datetime(year, month, 1)).days


def expand_rrule(rrule: str, dtstart: datetime, limit: int = 100) -> list[datetime]:
    s = rrule.strip()
    if s.upper().startswith("RRULE:"):
        s = s[6:]
    parts: dict[str, str] = {}
    for seg in s.split(";"):
        if not seg.strip():
            continue
        if "=" not in seg:
            raise ValueError(f"Bad segment: {seg}")
        k, v = seg.split("=", 1)
        parts[k.strip().upper()] = v.strip().upper()

    freq = parts.get("FREQ")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        raise ValueError(f"Invalid FREQ: {freq}")
    interval = int(parts.get("INTERVAL", "1"))
    if interval <= 0:
        raise ValueError("INTERVAL must be >= 1")
    count = int(parts["COUNT"]) if "COUNT" in parts else None
    if count is not None and count < 0:
        raise ValueError("COUNT must be >= 0")
    until = _parse_until(parts["UNTIL"]) if "UNTIL" in parts else None

    bymonth = [int(x) for x in parts["BYMONTH"].split(",")] if "BYMONTH" in parts else None
    bymonthday = [int(x) for x in parts["BYMONTHDAY"].split(",")] if "BYMONTHDAY" in parts else None
    byday_raw = parts["BYDAY"].split(",") if "BYDAY" in parts else None
    byday: list[tuple[int | None, int]] | None = None
    if byday_raw:
        byday = []
        for item in byday_raw:
            wd_str = item[-2:]
            if wd_str not in WD_MAP:
                raise ValueError(f"Invalid weekday: {item}")
            ord_str = item[:-2]
            ord_val = int(ord_str) if ord_str else None
            byday.append((ord_val, WD_MAP[wd_str]))

    max_out = limit if count is None else min(limit, count)
    if max_out == 0:
        return []

    results: list[datetime] = []
    time_kw = dict(hour=dtstart.hour, minute=dtstart.minute, second=dtstart.second, microsecond=dtstart.microsecond)

    def push(dt: datetime) -> bool:
        if dt < dtstart:
            return False
        if until is not None and dt > until:
            return True  # stop
        results.append(dt)
        return len(results) >= max_out

    if freq == "DAILY":
        cur = dtstart
        for _ in range(100000):
            if until is not None and cur > until:
                break
            ok = True
            if bymonth and cur.month not in bymonth:
                ok = False
            if ok and byday and cur.weekday() not in {wd for _, wd in byday}:
                ok = False
            if ok and bymonthday:
                md = _month_days(cur.year, cur.month)
                valid_days = {d if d > 0 else md + 1 + d for d in bymonthday}
                if cur.day not in valid_days:
                    ok = False
            if ok and push(cur):
                break
            cur += timedelta(days=interval)

    elif freq == "WEEKLY":
        week_start = dtstart - timedelta(days=dtstart.weekday())
        wds = sorted({wd for _, wd in byday}) if byday else [dtstart.weekday()]
        for _ in range(50000):
            if until is not None and week_start > until:
                break
            stop = False
            for wd in wds:
                cand = (week_start + timedelta(days=wd)).replace(**time_kw)
                if bymonth and cand.month not in bymonth:
                    continue
                if push(cand):
                    stop = True
                    break
            if stop:
                break
            week_start += timedelta(weeks=interval)

    elif freq == "MONTHLY":
        y, m = dtstart.year, dtstart.month
        for _ in range(20000):
            if until is not None and datetime(y, m, 1, **time_kw) > until:
                break
            if not bymonth or m in bymonth:
                md = _month_days(y, m)
                cands: set[int] = set()
                if byday:
                    for ord_val, wd in byday:
                        matches = [d for d in range(1, md + 1) if datetime(y, m, d).weekday() == wd]
                        if ord_val is None:
                            cands.update(matches)
                        elif ord_val > 0 and ord_val <= len(matches):
                            cands.add(matches[ord_val - 1])
                        elif ord_val < 0 and -ord_val <= len(matches):
                            cands.add(matches[ord_val])
                elif bymonthday:
                    for d in bymonthday:
                        dd = d if d > 0 else md + 1 + d
                        if 1 <= dd <= md:
                            cands.add(dd)
                else:
                    if dtstart.day <= md:
                        cands.add(dtstart.day)
                stop = False
                for d in sorted(cands):
                    if push(datetime(y, m, d, **time_kw)):
                        stop = True
                        break
                if stop:
                    break
            total_m = (y * 12 + (m - 1)) + interval
            y, m = divmod(total_m, 12)
            m += 1

    elif freq == "YEARLY":
        y = dtstart.year
        for _ in range(5000):
            if until is not None and datetime(y, 1, 1, **time_kw) > until:
                break
            months = sorted(bymonth) if bymonth else [dtstart.month]
            stop = False
            for m in months:
                md = _month_days(y, m)
                cands: set[int] = set()
                if byday:
                    for ord_val, wd in byday:
                        matches = [d for d in range(1, md + 1) if datetime(y, m, d).weekday() == wd]
                        if ord_val is None:
                            cands.update(matches)
                        elif ord_val > 0 and ord_val <= len(matches):
                            cands.add(matches[ord_val - 1])
                        elif ord_val < 0 and -ord_val <= len(matches):
                            cands.add(matches[ord_val])
                elif bymonthday:
                    for d in bymonthday:
                        dd = d if d > 0 else md + 1 + d
                        if 1 <= dd <= md:
                            cands.add(dd)
                else:
                    if dtstart.day <= md:
                        cands.add(dtstart.day)
                for d in sorted(cands):
                    if push(datetime(y, m, d, **time_kw)):
                        stop = True
                        break
                if stop:
                    break
            if stop:
                break
            y += interval

    return results
