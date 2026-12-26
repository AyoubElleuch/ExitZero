def solve_cdcl(clauses: list[list[int]]) -> dict[int, bool] | None:
    all_vars = sorted({abs(l) for c in clauses for l in c})
    if not clauses:
        return {}
    db: list[list[int]] = []
    for c in clauses:
        s = set(c)
        if any(-x in s for x in s):
            continue
        if not s:
            return None
        db.append(list(s))
    if not db:
        return {v: False for v in all_vars}

    var_to_idx = {v: i for i, v in enumerate(all_vars)}
    n = len(all_vars)
    # Remap literals to 1..n
    mapped: list[list[int]] = [
        [(var_to_idx[abs(l)] + 1) * (1 if l > 0 else -1) for l in c] for c in db
    ]

    val: list[int] = [0] * (n + 1)  # 0 unassigned, 1 True, -1 False
    level: list[int] = [0] * (n + 1)
    reason: list[int | None] = [None] * (n + 1)
    trail: list[int] = []
    trail_lim: list[int] = []
    activity: list[float] = [0.0] * (n + 1)
    bump = 1.0

    # Two-watched literals: watches[lit] -> list of clause indices
    watches: dict[int, list[int]] = {l: [] for v in range(1, n + 1) for l in (v, -v)}

    def lit_val(l: int) -> int:
        v = val[abs(l)]
        return v if l > 0 else -v

    def assign(l: int, lvl: int, rsn: int | None) -> None:
        v = abs(l)
        val[v] = 1 if l > 0 else -1
        level[v] = lvl
        reason[v] = rsn
        trail.append(l)

    def add_clause(c: list[int]) -> int | None:
        cid = len(mapped)
        mapped.append(c)
        if len(c) == 1:
            if lit_val(c[0]) == -1:
                return cid
            if lit_val(c[0]) == 0:
                assign(c[0], 0, cid)
            return None
        watches[c[0]].append(cid)
        watches[c[1]].append(cid)
        return None

    # Initialize watches for original clauses
    orig = mapped
    mapped = []
    for c in orig:
        if add_clause(c) is not None:
            return None

    qhead = [0]

    def propagate() -> int | None:
        while qhead[0] < len(trail):
            p = trail[qhead[0]]
            qhead[0] += 1
            false_lit = -p
            wlist = watches[false_lit]
            i = 0
            while i < len(wlist):
                cid = wlist[i]
                c = mapped[cid]
                if c[0] == false_lit:
                    c[0], c[1] = c[1], c[0]
                if lit_val(c[0]) == 1:
                    i += 1
                    continue
                found = False
                for k in range(2, len(c)):
                    if lit_val(c[k]) != -1:
                        c[1], c[k] = c[k], c[1]
                        watches[c[1]].append(cid)
                        wlist[i] = wlist[-1]
                        wlist.pop()
                        found = True
                        break
                if found:
                    continue
                if lit_val(c[0]) == -1:
                    return cid
                assign(c[0], len(trail_lim), cid)
                i += 1
        return None

    def backtrack(target_lvl: int) -> None:
        while len(trail_lim) > target_lvl:
            lim = trail_lim.pop()
            while len(trail) > lim:
                l = trail.pop()
                v = abs(l)
                val[v] = 0
                reason[v] = None
        qhead[0] = len(trail)

    def analyze(confl_cid: int) -> tuple[list[int], int]:
        nonlocal bump
        cur_lvl = len(trail_lim)
        seen = [False] * (n + 1)
        learned: list[int] = [0]
        counter = 0
        c = mapped[confl_cid]
        p = 0
        t_idx = len(trail) - 1
        while True:
            for lit in c:
                if lit == p:
                    continue
                v = abs(lit)
                if not seen[v] and level[v] > 0:
                    seen[v] = True
                    activity[v] += bump
                    if level[v] == cur_lvl:
                        counter += 1
                    else:
                        learned.append(lit)
            while not seen[abs(trail[t_idx])]:
                t_idx -= 1
            p = trail[t_idx]
            t_idx -= 1
            seen[abs(p)] = False
            counter -= 1
            if counter == 0:
                break
            rsn = reason[abs(p)]
            assert rsn is not None
            c = mapped[rsn]
        learned[0] = -p
        bump *= 1.05
        if bump > 1e100:
            for v in range(1, n + 1):
                activity[v] *= 1e-100
            bump *= 1e-100
        if len(learned) == 1:
            return learned, 0
        best_i = 1
        best_lvl = level[abs(learned[1])]
        for i in range(2, len(learned)):
            lv = level[abs(learned[i])]
            if lv > best_lvl:
                best_lvl = lv
                best_i = i
        learned[1], learned[best_i] = learned[best_i], learned[1]
        return learned, best_lvl

    while True:
        confl = propagate()
        if confl is not None:
            if len(trail_lim) == 0:
                return None
            learned, bt_lvl = analyze(confl)
            backtrack(bt_lvl)
            cid = len(mapped)
            mapped.append(learned)
            if len(learned) > 1:
                watches[learned[0]].append(cid)
                watches[learned[1]].append(cid)
            assign(learned[0], bt_lvl, cid)
        else:
            best_v = 0
            best_act = -1.0
            for v in range(1, n + 1):
                if val[v] == 0 and activity[v] > best_act:
                    best_act = activity[v]
                    best_v = v
            if best_v == 0:
                return {all_vars[v - 1]: (val[v] == 1) for v in range(1, n + 1)}
            trail_lim.append(len(trail))
            assign(best_v, len(trail_lim), None)
