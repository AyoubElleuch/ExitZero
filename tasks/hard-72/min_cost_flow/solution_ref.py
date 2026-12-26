from collections import deque


def min_cost_max_flow(
    n: int, edges: list[tuple[int, int, int, int]], source: int, sink: int
) -> tuple[int, int]:
    # Adjacency list: [to, rev_idx, cap, cost]
    graph: list[list[list[int]]] = [[] for _ in range(n)]

    def add_edge(u: int, v: int, cap: int, cost: int) -> None:
        if cap <= 0:
            return
        graph[u].append([v, len(graph[v]), cap, cost])
        graph[v].append([u, len(graph[u]) - 1, 0, -cost])

    for u, v, cap, cost in edges:
        add_edge(u, v, cap, cost)

    INF = 10**18
    total_flow = 0
    total_cost = 0

    while True:
        dist = [INF] * n
        in_q = [False] * n
        parent_v = [-1] * n
        parent_e = [-1] * n
        dist[source] = 0
        q = deque([source])
        in_q[source] = True

        while q:
            u = q.popleft()
            in_q[u] = False
            for ei, (v, _rev, cap, cost) in enumerate(graph[u]):
                if cap > 0 and dist[u] + cost < dist[v]:
                    dist[v] = dist[u] + cost
                    parent_v[v] = u
                    parent_e[v] = ei
                    if not in_q[v]:
                        q.append(v)
                        in_q[v] = True

        if dist[sink] == INF:
            break

        push = INF
        cur = sink
        while cur != source:
            p = parent_v[cur]
            ei = parent_e[cur]
            if graph[p][ei][2] < push:
                push = graph[p][ei][2]
            cur = p

        total_flow += push
        total_cost += push * dist[sink]
        cur = sink
        while cur != source:
            p = parent_v[cur]
            ei = parent_e[cur]
            e = graph[p][ei]
            e[2] -= push
            graph[cur][e[1]][2] += push
            cur = p

    return total_flow, total_cost
