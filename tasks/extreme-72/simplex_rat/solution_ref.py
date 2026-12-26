from fractions import Fraction


def solve_lp(
    c: list[int | Fraction],
    constraints: list[tuple[list[int | Fraction], str, int | Fraction]],
) -> tuple[str, Fraction | None, list[Fraction] | None]:
    n = len(c)
    m = len(constraints)
    c_f = [Fraction(x) for x in c]

    # Normalize each constraint so RHS >= 0
    rows: list[tuple[list[Fraction], str, Fraction]] = []
    for a, op, b in constraints:
        af = [Fraction(x) for x in a]
        bf = Fraction(b)
        if bf < 0:
            af = [-x for x in af]
            bf = -bf
            if op == "<=":
                op = ">="
            elif op == ">=":
                op = "<="
        rows.append((af, op, bf))

    # Build slack/surplus/artificial variables
    # Column layout: 0..n-1 original, then slacks/surplus, then artificials
    slack_cols: list[tuple[int, int]] = []  # (row_idx, sign)
    art_rows: list[int] = []
    for i, (_, op, _) in enumerate(rows):
        if op == "<=":
            slack_cols.append((i, 1))
        elif op == ">=":
            slack_cols.append((i, -1))
            art_rows.append(i)
        elif op == "=":
            art_rows.append(i)
        else:
            raise ValueError(f"Bad op: {op}")

    num_slack = len(slack_cols)
    num_art = len(art_rows)
    total_vars = n + num_slack + num_art

    tab: list[list[Fraction]] = [[Fraction(0)] * (total_vars + 1) for _ in range(m + 1)]
    basis: list[int] = [-1] * m

    for i, (af, _, bf) in enumerate(rows):
        for j in range(n):
            tab[i][j] = af[j]
        tab[i][total_vars] = bf

    for s_idx, (r_idx, sign) in enumerate(slack_cols):
        col = n + s_idx
        tab[r_idx][col] = Fraction(sign)
        if sign == 1:
            basis[r_idx] = col

    art_start = n + num_slack
    for a_idx, r_idx in enumerate(art_rows):
        col = art_start + a_idx
        tab[r_idx][col] = Fraction(1)
        basis[r_idx] = col

    def pivot(pr: int, pc: int) -> None:
        pv = tab[pr][pc]
        for j in range(total_vars + 1):
            tab[pr][j] /= pv
        for i in range(len(tab)):
            if i == pr:
                continue
            fac = tab[i][pc]
            if fac != 0:
                for j in range(total_vars + 1):
                    tab[i][j] -= fac * tab[pr][j]
        basis[pr] = pc

    def run_simplex(active_cols: int) -> str:
        while True:
            # Bland's rule: smallest index with negative reduced cost (minimizing -obj)
            pc = -1
            for j in range(active_cols):
                if tab[m][j] < 0:
                    pc = j
                    break
            if pc == -1:
                return "optimal"
            pr = -1
            best_ratio: Fraction | None = None
            for i in range(m):
                if tab[i][pc] > 0:
                    ratio = tab[i][total_vars] / tab[i][pc]
                    if best_ratio is None or ratio < best_ratio or (ratio == best_ratio and basis[i] < basis[pr]):
                        best_ratio = ratio
                        pr = i
            if pr == -1:
                return "unbounded"
            pivot(pr, pc)

    # Phase 1 if artificial vars exist
    if num_art > 0:
        # Minimize sum(art) -> maximize -sum(art) -> obj row has +1 on art, subtract art rows
        for j in range(total_vars + 1):
            tab[m][j] = Fraction(0)
        for a_idx in range(num_art):
            tab[m][art_start + a_idx] = Fraction(1)
        for i in range(m):
            if basis[i] >= art_start:
                for j in range(total_vars + 1):
                    tab[m][j] -= tab[i][j]
        run_simplex(total_vars)
        if tab[m][total_vars] < 0:
            # Since we minimized sum(art), objective value is -tab[m][total_vars]
            return ("infeasible", None, None)
        # Pivot out any artificial still in basis
        for i in range(m):
            if basis[i] >= art_start:
                for j in range(art_start):
                    if tab[i][j] != 0:
                        pivot(i, j)
                        break

    # Phase 2: maximize c . x (minimize -c . x)
    for j in range(total_vars + 1):
        tab[m][j] = Fraction(0)
    for j in range(n):
        tab[m][j] = -c_f[j]
    for i in range(m):
        bcol = basis[i]
        if bcol < art_start and tab[m][bcol] != 0:
            fac = tab[m][bcol]
            for j in range(total_vars + 1):
                tab[m][j] -= fac * tab[i][j]

    status = run_simplex(art_start)
    if status == "unbounded":
        return ("unbounded", None, None)

    sol = [Fraction(0)] * n
    for i in range(m):
        if 0 <= basis[i] < n:
            sol[basis[i]] = tab[i][total_vars]
    opt_val = sum((c_f[j] * sol[j] for j in range(n)), Fraction(0))
    return ("optimal", opt_val, sol)
