class LinkCutTree:
    def __init__(self, weights: list[int]) -> None:
        n = len(weights)
        self.val = list(weights)
        self.sum = list(weights)
        self.ch = [[-1, -1] for _ in range(n)]
        self.par = [-1] * n
        self.rev = [False] * n

    def _is_root(self, x: int) -> bool:
        p = self.par[x]
        return p == -1 or (self.ch[p][0] != x and self.ch[p][1] != x)

    def _pull(self, x: int) -> None:
        s = self.val[x]
        l, r = self.ch[x]
        if l != -1:
            s += self.sum[l]
        if r != -1:
            s += self.sum[r]
        self.sum[x] = s

    def _push(self, x: int) -> None:
        if self.rev[x]:
            l, r = self.ch[x]
            self.ch[x][0], self.ch[x][1] = r, l
            if l != -1:
                self.rev[l] = not self.rev[l]
            if r != -1:
                self.rev[r] = not self.rev[r]
            self.rev[x] = False

    def _rotate(self, x: int) -> None:
        p = self.par[x]
        g = self.par[p]
        d = 1 if self.ch[p][1] == x else 0
        if not self._is_root(p):
            self.ch[g][1 if self.ch[g][1] == p else 0] = x
        self.par[x] = g
        b = self.ch[x][d ^ 1]
        self.ch[p][d] = b
        if b != -1:
            self.par[b] = p
        self.ch[x][d ^ 1] = p
        self.par[p] = x
        self._pull(p)
        self._pull(x)

    def _splay(self, x: int) -> None:
        stk = [x]
        cur = x
        while not self._is_root(cur):
            cur = self.par[cur]
            stk.append(cur)
        for node in reversed(stk):
            self._push(node)
        while not self._is_root(x):
            p = self.par[x]
            g = self.par[p]
            if not self._is_root(p):
                if (self.ch[p][0] == x) == (self.ch[g][0] == p):
                    self._rotate(p)
                else:
                    self._rotate(x)
            self._rotate(x)

    def _access(self, x: int) -> None:
        last = -1
        cur = x
        while cur != -1:
            self._splay(cur)
            self.ch[cur][1] = last
            self._pull(cur)
            last = cur
            cur = self.par[cur]
        self._splay(x)

    def _make_root(self, x: int) -> None:
        self._access(x)
        self.rev[x] = not self.rev[x]
        self._push(x)

    def _find_root(self, x: int) -> int:
        self._access(x)
        while True:
            self._push(x)
            if self.ch[x][0] == -1:
                break
            x = self.ch[x][0]
        self._splay(x)
        return x

    def connected(self, u: int, v: int) -> bool:
        if u == v:
            return True
        return self._find_root(u) == self._find_root(v)

    def link(self, u: int, v: int) -> bool:
        self._make_root(u)
        if self._find_root(v) == u:
            return False
        self.par[u] = v
        return True

    def cut(self, u: int, v: int) -> bool:
        self._make_root(u)
        self._access(v)
        if self.ch[v][0] != u or self.ch[u][1] != -1:
            return False
        self.ch[v][0] = -1
        self.par[u] = -1
        self._pull(v)
        return True

    def update(self, u: int, weight: int) -> None:
        self._splay(u)
        self.val[u] = weight
        self._pull(u)

    def path_sum(self, u: int, v: int) -> int | None:
        if not self.connected(u, v):
            return None
        self._make_root(u)
        self._access(v)
        return self.sum[v]
