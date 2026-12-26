def earley_parse(grammar: dict[str, list[list[str]]], start: str, tokens: list[str]) -> bool:
    nonterms = set(grammar.keys())

    # Precompute nullable non-terminals (fixed point)
    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for nt, prods in grammar.items():
            if nt in nullable:
                continue
            for prod in prods:
                if all(sym in nullable for sym in prod):
                    nullable.add(nt)
                    changed = True
                    break

    n = len(tokens)
    # Each chart[i] holds list + set of (lhs, prod_idx, dot, origin)
    charts: list[list[tuple[str, int, int, int]]] = [[] for _ in range(n + 1)]
    seen: list[set[tuple[str, int, int, int]]] = [set() for _ in range(n + 1)]

    def add(i: int, item: tuple[str, int, int, int]) -> None:
        if item not in seen[i]:
            seen[i].add(item)
            charts[i].append(item)

    aug_start = "__START__"
    aug_prods = [[start]]

    def get_prod(lhs: str, pidx: int) -> list[str]:
        return aug_prods[pidx] if lhs == aug_start else grammar[lhs][pidx]

    add(0, (aug_start, 0, 0, 0))

    for i in range(n + 1):
        idx = 0
        while idx < len(charts[i]):
            lhs, pidx, dot, origin = charts[i][idx]
            idx += 1
            rhs = get_prod(lhs, pidx)
            if dot < len(rhs):
                sym = rhs[dot]
                if sym in nonterms:
                    # Predict
                    for npidx in range(len(grammar[sym])):
                        add(i, (sym, npidx, 0, i))
                    # Aycock-Horspool nullable advancement
                    if sym in nullable:
                        add(i, (lhs, pidx, dot + 1, origin))
                else:
                    # Scan
                    if i < n and tokens[i] == sym:
                        add(i + 1, (lhs, pidx, dot + 1, origin))
            else:
                # Complete
                for plhs, ppidx, pdot, porig in list(charts[origin]):
                    prhs = get_prod(plhs, ppidx)
                    if pdot < len(prhs) and prhs[pdot] == lhs:
                        add(i, (plhs, ppidx, pdot + 1, porig))

    return (aug_start, 0, 1, 0) in seen[n]
