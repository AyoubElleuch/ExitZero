def hungarian(cost_matrix: list[list[int | float]]) -> tuple[float, list[tuple[int, int]]]:
    if not cost_matrix or not cost_matrix[0]:
        return 0.0, []
    r = len(cost_matrix)
    c = len(cost_matrix[0])
    transposed = False
    if r > c:
        mat = [[float(cost_matrix[i][j]) for i in range(r)] for j in range(c)]
        r, c = c, r
        transposed = True
    else:
        mat = [[float(x) for x in row] for row in cost_matrix]

    u = [0.0] * (r + 1)
    v = [0.0] * (c + 1)
    p = [0] * (c + 1)
    way = [0] * (c + 1)
    INF = float("inf")

    for i in range(1, r + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (c + 1)
        used = [False] * (c + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, c + 1):
                if not used[j]:
                    cur = mat[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(c + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    pairs: list[tuple[int, int]] = []
    total = 0.0
    for j in range(1, c + 1):
        if p[j] != 0:
            ri = p[j] - 1
            ci = j - 1
            total += mat[ri][ci]
            pairs.append((ci, ri) if transposed else (ri, ci))
    pairs.sort()
    return total, pairs
