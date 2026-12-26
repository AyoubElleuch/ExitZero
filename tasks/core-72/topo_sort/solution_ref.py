import heapq


def topo_sort(nodes: list[str], edges: list[tuple[str, str]]) -> list[str]:
    all_nodes: set[str] = set(nodes)
    unique_edges: set[tuple[str, str]] = set()
    for u, v in edges:
        all_nodes.add(u)
        all_nodes.add(v)
        unique_edges.add((u, v))

    adj: dict[str, list[str]] = {n: [] for n in all_nodes}
    indeg: dict[str, int] = {n: 0 for n in all_nodes}
    for u, v in unique_edges:
        adj[u].append(v)
        indeg[v] += 1

    heap = [n for n, d in indeg.items() if d == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        cur = heapq.heappop(heap)
        order.append(cur)
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, nxt)

    if len(order) != len(all_nodes):
        raise ValueError("graph contains a cycle")
    return order
