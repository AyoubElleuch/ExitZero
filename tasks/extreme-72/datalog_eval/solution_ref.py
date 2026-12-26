def _is_var(arg: object) -> bool:
    return isinstance(arg, str) and len(arg) > 0 and (arg[0].isupper() or arg[0] == "?")


def eval_datalog(
    facts: list[tuple[str, tuple]],
    rules: list[tuple[tuple[str, tuple[str, ...]], list[tuple[bool, str, tuple[str, ...]]]]],
) -> dict[str, set[tuple]]:
    preds: set[str] = {p for p, _ in facts}
    for (hp, _), body in rules:
        preds.add(hp)
        for _, bp, _ in body:
            preds.add(bp)

    # Bellman-Ford stratification: stratum[head] >= stratum[body] (+1 if negated)
    stratum: dict[str, int] = {p: 0 for p in preds}
    max_s = len(preds)
    for _ in range(max_s + 1):
        changed = False
        for (hp, _), body in rules:
            for pos, bp, _ in body:
                req = stratum[bp] + (0 if pos else 1)
                if stratum[hp] < req:
                    stratum[hp] = req
                    changed = True
                    if req > max_s:
                        raise ValueError("Unstratifiable cycle through negation")
        if not changed:
            break
    if any(stratum[p] > max_s for p in preds):
        raise ValueError("Unstratifiable cycle through negation")

    db: dict[str, set[tuple]] = {p: set() for p in preds}
    for p, tup in facts:
        db[p].add(tuple(tup))

    by_stratum: dict[int, list] = {}
    for rule in rules:
        s = stratum[rule[0][0]]
        by_stratum.setdefault(s, []).append(rule)

    def match_pos(lits: list[tuple[str, tuple[str, ...]]], idx: int, env: dict[str, object]):
        if idx == len(lits):
            yield env
            return
        pred, args = lits[idx]
        for row in list(db[pred]):
            if len(row) != len(args):
                continue
            env2 = dict(env)
            ok = True
            for a, val in zip(args, row):
                if _is_var(a):
                    if a in env2:
                        if env2[a] != val:
                            ok = False
                            break
                    else:
                        env2[a] = val
                else:
                    if a != val:
                        ok = False
                        break
            if ok:
                yield from match_pos(lits, idx + 1, env2)

    for s in sorted(by_stratum):
        s_rules = by_stratum[s]
        changed = True
        while changed:
            changed = False
            for (hp, hargs), body in s_rules:
                pos_lits = [(bp, bargs) for pos, bp, bargs in body if pos]
                neg_lits = [(bp, bargs) for pos, bp, bargs in body if not pos]
                for env in match_pos(pos_lits, 0, {}):
                    neg_ok = True
                    for np, nargs in neg_lits:
                        inst = tuple(env[a] if _is_var(a) else a for a in nargs)
                        if inst in db[np]:
                            neg_ok = False
                            break
                    if not neg_ok:
                        continue
                    htup = tuple(env[a] if _is_var(a) else a for a in hargs)
                    if htup not in db[hp]:
                        db[hp].add(htup)
                        changed = True

    return db
