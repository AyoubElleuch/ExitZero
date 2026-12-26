import re

_IDENT_RE = re.compile(r"^[0-9A-Za-z-]+$")
_NUM_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")


def parse_semver(version: str) -> tuple[int, int, int, tuple[str | int, ...]]:
    if not isinstance(version, str) or not version:
        raise ValueError("empty version")
    rest = version
    if "+" in rest:
        rest, build = rest.split("+", 1)
        if not build:
            raise ValueError("empty build metadata")
        for seg in build.split("."):
            if not seg or not _IDENT_RE.match(seg):
                raise ValueError(f"invalid build segment: {seg!r}")

    pre_tuple: tuple[str | int, ...] = ()
    if "-" in rest:
        rest, pre = rest.split("-", 1)
        if not pre:
            raise ValueError("empty prerelease")
        pre_items: list[str | int] = []
        for seg in pre.split("."):
            if not seg or not _IDENT_RE.match(seg):
                raise ValueError(f"invalid prerelease segment: {seg!r}")
            if seg.isdigit():
                if not _NUM_RE.match(seg):
                    raise ValueError(f"leading zero in prerelease: {seg!r}")
                pre_items.append(int(seg))
            else:
                pre_items.append(seg)
        pre_tuple = tuple(pre_items)

    parts = rest.split(".")
    if len(parts) != 3:
        raise ValueError(f"expected MAJOR.MINOR.PATCH, got {version!r}")
    nums: list[int] = []
    for p in parts:
        if not _NUM_RE.match(p):
            raise ValueError(f"invalid numeric component: {p!r}")
        nums.append(int(p))
    return (nums[0], nums[1], nums[2], pre_tuple)


def _cmp_parsed(
    a: tuple[int, int, int, tuple[str | int, ...]],
    b: tuple[int, int, int, tuple[str | int, ...]],
) -> int:
    if a[:3] != b[:3]:
        return -1 if a[:3] < b[:3] else 1
    pa, pb = a[3], b[3]
    if not pa and not pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    for ia, ib in zip(pa, pb):
        if ia == ib:
            continue
        if isinstance(ia, int) and isinstance(ib, int):
            return -1 if ia < ib else 1
        if isinstance(ia, int):
            return -1
        if isinstance(ib, int):
            return 1
        return -1 if ia < ib else 1
    if len(pa) == len(pb):
        return 0
    return -1 if len(pa) < len(pb) else 1


def compare_semver(a: str, b: str) -> int:
    return _cmp_parsed(parse_semver(a), parse_semver(b))


def satisfies(version: str, constraint: str) -> bool:
    v = parse_semver(version)
    clauses = constraint.strip().split()
    if not clauses:
        raise ValueError("empty constraint")
    for clause in clauses:
        if clause.startswith("^"):
            base = parse_semver(clause[1:])
            M, m, p, _ = base
            if M > 0:
                upper = (M + 1, 0, 0, ())
            elif m > 0:
                upper = (0, m + 1, 0, ())
            else:
                upper = (0, 0, p + 1, ())
            if not (_cmp_parsed(v, base) >= 0 and _cmp_parsed(v, upper) < 0):
                return False
        elif clause.startswith("~"):
            base = parse_semver(clause[1:])
            M, m, _, _ = base
            upper = (M, m + 1, 0, ())
            if not (_cmp_parsed(v, base) >= 0 and _cmp_parsed(v, upper) < 0):
                return False
        elif clause.startswith(">="):
            if _cmp_parsed(v, parse_semver(clause[2:])) < 0:
                return False
        elif clause.startswith("<="):
            if _cmp_parsed(v, parse_semver(clause[2:])) > 0:
                return False
        elif clause.startswith(">"):
            if _cmp_parsed(v, parse_semver(clause[1:])) <= 0:
                return False
        elif clause.startswith("<"):
            if _cmp_parsed(v, parse_semver(clause[1:])) >= 0:
                return False
        else:
            if _cmp_parsed(v, parse_semver(clause)) != 0:
                return False
    return True
