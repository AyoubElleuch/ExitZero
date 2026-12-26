import re

_TOK = re.compile(r"\s*(?:(?P<ARR>->)|(?P<NUM>\d+)|(?P<ID>[A-Za-z_][A-Za-z0-9_]*)|(?P<SYM>[(),=])|(?P<BAD>.))")
_KWS = {"fun", "let", "in", "if", "then", "else", "true", "false"}


def _lex(s: str) -> list[tuple[str, str]]:
    out = []
    pos = 0
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m:
            break
        pos = m.end()
        g = m.lastgroup
        if not g:
            continue
        if g == "BAD":
            raise ValueError(f"Bad char: {m.group(g)}")
        out.append((g, m.group(g)))
    out.append(("EOF", ""))
    return out


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def eat(self, k=None, v=None):
        t = self.toks[self.i]
        if k and t[0] != k:
            raise ValueError(f"Expected {k}, got {t}")
        if v and t[1] != v:
            raise ValueError(f"Expected {v}, got {t}")
        self.i += 1
        return t

    def parse(self):
        e = self.parse_expr()
        if self.peek()[0] != "EOF":
            raise ValueError(f"Trailing: {self.peek()}")
        return e

    def parse_expr(self):
        if self.peek() == ("ID", "fun"):
            self.eat()
            x = self.eat("ID")[1]
            self.eat("ARR")
            return ("lam", x, self.parse_expr())
        if self.peek() == ("ID", "let"):
            self.eat()
            x = self.eat("ID")[1]
            self.eat("SYM", "=")
            e1 = self.parse_expr()
            self.eat("ID", "in")
            e2 = self.parse_expr()
            return ("let", x, e1, e2)
        if self.peek() == ("ID", "if"):
            self.eat()
            c = self.parse_expr()
            self.eat("ID", "then")
            t = self.parse_expr()
            self.eat("ID", "else")
            f = self.parse_expr()
            return ("if", c, t, f)
        return self.parse_app()

    def parse_app(self):
        e = self.parse_atom()
        while True:
            k, v = self.peek()
            if k == "NUM" or (k == "ID" and v not in ("in", "then", "else")) or (k, v) == ("SYM", "("):
                e = ("app", e, self.parse_atom())
            else:
                break
        return e

    def parse_atom(self):
        k, v = self.peek()
        if k == "NUM":
            self.eat()
            return ("int",)
        if (k, v) in (("ID", "true"), ("ID", "false")):
            self.eat()
            return ("bool",)
        if k == "ID" and v not in _KWS:
            self.eat()
            return ("var", v)
        if (k, v) == ("SYM", "("):
            self.eat()
            e1 = self.parse_expr()
            if self.peek() == ("SYM", ","):
                self.eat()
                e2 = self.parse_expr()
                self.eat("SYM", ")")
                return ("pair", e1, e2)
            self.eat("SYM", ")")
            return e1
        raise ValueError(f"Unexpected: {self.peek()}")


# Types: ("tvar", id), ("tcon", "int"|"bool"), ("tarr", a, b), ("tpair", a, b)
def _apply_s(s: dict[int, tuple], t: tuple) -> tuple:
    tag = t[0]
    if tag == "tvar":
        return _apply_s(s, s[t[1]]) if t[1] in s else t
    if tag == "tcon":
        return t
    if tag == "tarr":
        return ("tarr", _apply_s(s, t[1]), _apply_s(s, t[2]))
    if tag == "tpair":
        return ("tpair", _apply_s(s, t[1]), _apply_s(s, t[2]))
    return t


def _ftv_type(t: tuple) -> set[int]:
    tag = t[0]
    if tag == "tvar": return {t[1]}
    if tag == "tcon": return set()
    return _ftv_type(t[1]) | _ftv_type(t[2])


def _compose(s2: dict[int, tuple], s1: dict[int, tuple]) -> dict[int, tuple]:
    out = {k: _apply_s(s2, v) for k, v in s1.items()}
    out.update(s2)
    return out


def _unify(t1: tuple, t2: tuple) -> dict[int, tuple]:
    if t1 == t2:
        return {}
    if t1[0] == "tvar":
        if t1[1] in _ftv_type(t2):
            raise ValueError("Occurs check failed (infinite type)")
        return {t1[1]: t2}
    if t2[0] == "tvar":
        if t2[1] in _ftv_type(t1):
            raise ValueError("Occurs check failed (infinite type)")
        return {t2[1]: t1}
    if t1[0] == t2[0] and t1[0] in ("tarr", "tpair"):
        s1 = _unify(t1[1], t2[1])
        s2 = _unify(_apply_s(s1, t1[2]), _apply_s(s1, t2[2]))
        return _compose(s2, s1)
    raise ValueError(f"Type mismatch: {t1} vs {t2}")


def infer_type(expr: str) -> str:
    ast = _Parser(_lex(expr)).parse()
    fresh_id = [0]

    def fresh() -> tuple:
        fresh_id[0] += 1
        return ("tvar", fresh_id[0])

    def apply_env(s, env):
        return {k: (q, _apply_s(s, t)) for k, (q, t) in env.items()}

    def ftv_env(env) -> set[int]:
        out: set[int] = set()
        for q, t in env.values():
            out |= _ftv_type(t) - q
        return out

    def generalize(env, t) -> tuple[set[int], tuple]:
        return (_ftv_type(t) - ftv_env(env), t)

    def instantiate(scheme: tuple[set[int], tuple]) -> tuple:
        q, t = scheme
        s = {v: fresh() for v in q}
        return _apply_s(s, t)

    def W(env: dict[str, tuple[set[int], tuple]], node) -> tuple[dict[int, tuple], tuple]:
        tag = node[0]
        if tag == "int": return {}, ("tcon", "int")
        if tag == "bool": return {}, ("tcon", "bool")
        if tag == "var":
            if node[1] not in env:
                raise ValueError(f"Unbound variable: {node[1]}")
            return {}, instantiate(env[node[1]])
        if tag == "lam":
            tv = fresh()
            env2 = dict(env)
            env2[node[1]] = (set(), tv)
            s1, t1 = W(env2, node[2])
            return s1, ("tarr", _apply_s(s1, tv), t1)
        if tag == "app":
            s1, t1 = W(env, node[1])
            s2, t2 = W(apply_env(s1, env), node[2])
            tv = fresh()
            s3 = _unify(_apply_s(s2, t1), ("tarr", t2, tv))
            return _compose(s3, _compose(s2, s1)), _apply_s(s3, tv)
        if tag == "let":
            s1, t1 = W(env, node[2])
            env1 = apply_env(s1, env)
            env2 = dict(env1)
            env2[node[1]] = generalize(env1, t1)
            s2, t2 = W(env2, node[3])
            return _compose(s2, s1), t2
        if tag == "if":
            s1, tc = W(env, node[1])
            s2 = _unify(tc, ("tcon", "bool"))
            s12 = _compose(s2, s1)
            s3, tt = W(apply_env(s12, env), node[2])
            s123 = _compose(s3, s12)
            s4, tf = W(apply_env(s123, env), node[3])
            s5 = _unify(_apply_s(s4, tt), tf)
            return _compose(s5, _compose(s4, s123)), _apply_s(s5, tf)
        if tag == "pair":
            s1, t1 = W(env, node[1])
            s2, t2 = W(apply_env(s1, env), node[2])
            return _compose(s2, s1), ("tpair", _apply_s(s2, t1), t2)
        raise ValueError(f"Bad node: {tag}")

    s, t = W({}, ast)
    t = _apply_s(s, t)
    names: dict[int, str] = {}

    def fmt(ty: tuple, in_left: bool = False) -> str:
        if ty[0] == "tcon":
            return ty[1]
        if ty[0] == "tvar":
            if ty[1] not in names:
                names[ty[1]] = "'" + chr(ord("a") + len(names))
            return names[ty[1]]
        if ty[0] == "tpair":
            return f"({fmt(ty[1])}, {fmt(ty[2])})"
        if ty[0] == "tarr":
            res = f"{fmt(ty[1], True)} -> {fmt(ty[2], False)}"
            return f"({res})" if in_left else res
        return "?"

    return fmt(t)
