def tarjan_scc(n: int, edges: list[tuple[int, int]]) -> list[list[int]]:
    adj: list[list[int]] = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)

    index = 0
    indices = [-1] * n
    lowlink = [0] * n
    on_stack = [False] * n
    tarjan_stack: list[int] = []
    sccs: list[list[int]] = []

    for start in range(n):
        if indices[start] != -1:
            continue
        call_stack: list[tuple[int, int]] = [(start, 0)]
        indices[start] = lowlink[start] = index
        index += 1
        tarjan_stack.append(start)
        on_stack[start] = True

        while call_stack:
            u, ei = call_stack[-1]
            if ei < len(adj[u]):
                call_stack[-1] = (u, ei + 1)
                v = adj[u][ei]
                if indices[v] == -1:
                    indices[v] = lowlink[v] = index
                    index += 1
                    tarjan_stack.append(v)
                    on_stack[v] = True
                    call_stack.append((v, 0))
                elif on_stack[v]:
                    if indices[v] < lowlink[u]:
                        lowlink[u] = indices[v]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[u] < lowlink[parent]:
                        lowlink[parent] = lowlink[u]
                if lowlink[u] == indices[u]:
                    comp: list[int] = []
                    while True:
                        w = tarjan_stack.pop()
                        on_stack[w] = False
                        comp.append(w)
                        if w == u:
                            break
                    comp.sort()
                    sccs.append(comp)
    return sccs


def solve_2sat(n_vars: int, clauses: list[tuple[int, int]]) -> dict[int, bool] | None:
    # Node 2*(v-1) = +v, 2*(v-1)+1 = -v
    def lit_node(lit: int) -> int:
        v = abs(lit) - 1
        return 2 * v if lit > 0 else 2 * v + 1

    def neg_node(node: int) -> int:
        return node ^ 1

    edges: list[tuple[int, int]] = []
    for a, b in clauses:
        na, nb = lit_node(a), lit_node(b)
        edges.append((neg_node(na), nb))
        edges.append((neg_node(nb), na))

    sccs = tarjan_scc(2 * n_vars, edges)
    comp_id = [0] * (2 * n_vars)
    for cid, comp in enumerate(sccs):
        for u in comp:
            comp_id[u] = cid

    ans: dict[int, bool] = {}
    for v in range(1, n_vars + 1):
        p = 2 * (v - 1)
        n = p + 1
        if comp_id[p] == comp_id[n]:
            return None
        # Tarjan outputs sinks first -> smaller comp_id is later in topo order -> assign True
        ans[v] = comp_id[p] < comp_id[n]
    return ans
