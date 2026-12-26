import re

_TOK = re.compile(
    r"\s*(?:"
    r"(?P<NUM>\d+)"
    r"|(?P<OP>==|!=|<=|>=|[+\-*/%<>=(){};,])"
    r"|(?P<ID>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<BAD>.)"
    r")"
)


def _lex(src: str) -> list[tuple[str, str]]:
    src = src.strip()
    out: list[tuple[str, str]] = []
    pos = 0
    while pos < len(src):
        m = _TOK.match(src, pos)
        if not m:
            break
        pos = m.end()
        g = m.lastgroup
        if g is None:
            continue
        if g == "BAD":
            raise ValueError(f"Bad char: {m.group('BAD')}")
        out.append((g, m.group(g)))
    out.append(("EOF", ""))
    return out


class _Parser:
    def __init__(self, toks: list[tuple[str, str]]) -> None:
        self.toks = toks
        self.i = 0

    def peek(self, off: int = 0) -> tuple[str, str]:
        idx = self.i + off
        return self.toks[idx] if idx < len(self.toks) else ("EOF", "")

    def eat(self, k: str | None = None, v: str | None = None) -> tuple[str, str]:
        t = self.peek()
        if k and t[0] != k:
            raise ValueError(f"Expected {k}, got {t}")
        if v and t[1] != v:
            raise ValueError(f"Expected {v}, got {t}")
        self.i += 1
        return t

    def parse_stmts(self, stop: str = "EOF"):
        stmts = []
        while self.peek()[0] != "EOF" and self.peek() != ("OP", stop):
            stmts.append(self.parse_stmt())
            if self.peek() == ("OP", ";"):
                self.eat("OP", ";")
        return stmts

    def parse_block(self):
        self.eat("OP", "{")
        stmts = self.parse_stmts("}")
        self.eat("OP", "}")
        return ("block", stmts)

    def parse_stmt(self):
        if self.peek() == ("ID", "let"):
            self.eat("ID", "let")
            name = self.eat("ID")[1]
            self.eat("OP", "=")
            val = self.parse_expr()
            return ("let", name, val)
        if self.peek() == ("ID", "while"):
            self.eat("ID", "while")
            self.eat("OP", "(")
            cond = self.parse_expr()
            self.eat("OP", ")")
            body = self.parse_block()
            return ("while", cond, body)
        return self.parse_expr()

    def parse_expr(self):
        if self.peek()[0] == "ID" and self.peek(1) == ("OP", "="):
            name = self.eat("ID")[1]
            self.eat("OP", "=")
            val = self.parse_expr()
            return ("assign", name, val)
        return self.parse_cmp()

    def parse_cmp(self):
        n = self.parse_add()
        while self.peek()[0] == "OP" and self.peek()[1] in ("==", "!=", "<", "<=", ">", ">="):
            op = self.eat()[1]
            n = ("bin", op, n, self.parse_add())
        return n

    def parse_add(self):
        n = self.parse_mul()
        while self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            n = ("bin", op, n, self.parse_mul())
        return n

    def parse_mul(self):
        n = self.parse_unary()
        while self.peek()[0] == "OP" and self.peek()[1] in ("*", "/", "%"):
            op = self.eat()[1]
            n = ("bin", op, n, self.parse_unary())
        return n

    def parse_unary(self):
        if self.peek() == ("OP", "-"):
            self.eat()
            return ("neg", self.parse_unary())
        return self.parse_call()

    def parse_call(self):
        n = self.parse_atom()
        while self.peek() == ("OP", "("):
            self.eat("OP", "(")
            args = []
            if self.peek() != ("OP", ")"):
                args.append(self.parse_expr())
                while self.peek() == ("OP", ","):
                    self.eat("OP", ",")
                    args.append(self.parse_expr())
            self.eat("OP", ")")
            n = ("call", n, args)
        return n

    def parse_atom(self):
        k, v = self.peek()
        if k == "NUM":
            self.eat()
            return ("num", int(v))
        if (k, v) == ("ID", "fn"):
            self.eat()
            self.eat("OP", "(")
            params = []
            if self.peek() != ("OP", ")"):
                params.append(self.eat("ID")[1])
                while self.peek() == ("OP", ","):
                    self.eat("OP", ",")
                    params.append(self.eat("ID")[1])
            self.eat("OP", ")")
            body = self.parse_block()
            return ("fn", params, body)
        if (k, v) == ("ID", "if"):
            self.eat()
            self.eat("OP", "(")
            cond = self.parse_expr()
            self.eat("OP", ")")
            then_b = self.parse_block()
            else_b = None
            if self.peek() == ("ID", "else"):
                self.eat("ID", "else")
                else_b = self.parse_block()
            return ("if", cond, then_b, else_b)
        if k == "ID":
            self.eat()
            return ("var", v)
        if (k, v) == ("OP", "("):
            self.eat("OP", "(")
            e = self.parse_expr()
            self.eat("OP", ")")
            return e
        if (k, v) == ("OP", "{"):
            return self.parse_block()
        raise ValueError(f"Unexpected token: {self.peek()}")


class _Cell:
    def __init__(self, val: object) -> None:
        self.val = val


class _Env:
    def __init__(self, parent: "_Env | None" = None) -> None:
        self.parent = parent
        self.cells: dict[str, _Cell] = {}

    def define(self, name: str, val: object) -> _Cell:
        c = _Cell(val)
        self.cells[name] = c
        return c

    def resolve(self, name: str) -> _Cell:
        cur: _Env | None = self
        while cur is not None:
            if name in cur.cells:
                return cur.cells[name]
            cur = cur.parent
        raise ValueError(f"Undefined variable: {name}")


class _Closure:
    def __init__(self, params: list[str], body, env: _Env) -> None:
        self.params = params
        self.body = body
        self.env = env


def _eval(node, env: _Env):
    tag = node[0]
    if tag == "num":
        return node[1]
    if tag == "var":
        return env.resolve(node[1]).val
    if tag == "let":
        _, name, vnode = node
        # Pre-bind cell for self-recursion
        cell = env.define(name, 0)
        val = _eval(vnode, env)
        cell.val = val
        return val
    if tag == "assign":
        _, name, vnode = node
        val = _eval(vnode, env)
        env.resolve(name).val = val
        return val
    if tag == "block":
        sub = _Env(env)
        res = 0
        for s in node[1]:
            res = _eval(s, sub)
        return res
    if tag == "if":
        _, c, tb, eb = node
        if _eval(c, env) != 0:
            return _eval(tb, env)
        return _eval(eb, env) if eb is not None else 0
    if tag == "while":
        _, c, body = node
        res = 0
        while _eval(c, env) != 0:
            res = _eval(body, env)
        return res
    if tag == "fn":
        return _Closure(node[1], node[2], env)
    if tag == "neg":
        return -_eval(node[1], env)
    if tag == "bin":
        _, op, ln, rn = node
        a = _eval(ln, env)
        b = _eval(rn, env)
        if op == "+": return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/": return int(a // b)
        if op == "%": return a % b
        if op == "==": return 1 if a == b else 0
        if op == "!=": return 1 if a != b else 0
        if op == "<": return 1 if a < b else 0
        if op == "<=": return 1 if a <= b else 0
        if op == ">": return 1 if a > b else 0
        if op == ">=": return 1 if a >= b else 0
    if tag == "call":
        fn = _eval(node[1], env)
        if not isinstance(fn, _Closure):
            raise ValueError("Not callable")
        args = [_eval(a, env) for a in node[2]]
        if len(args) != len(fn.params):
            raise ValueError("Arity mismatch")
        call_env = _Env(fn.env)
        for p, a in zip(fn.params, args):
            call_env.define(p, a)
        return _eval(fn.body, call_env)
    raise ValueError(f"Unknown node: {tag}")


def run_program(source: str) -> int:
    stmts = _Parser(_lex(source)).parse_stmts("EOF")
    env = _Env()
    res = 0
    for s in stmts:
        res = _eval(s, env)
    if not isinstance(res, int):
        raise ValueError("Program did not evaluate to int")
    return res
