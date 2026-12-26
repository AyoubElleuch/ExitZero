import re

_TOK_RE = re.compile(
    r"\s*(?:"
    r"(?P<NUM>\d+(?:\.\d+)?)"
    r"|(?P<OP>\*\*|==|!=|<=|>=|&&|\|\||[+\-*/%<>?:(),=!])"
    r"|(?P<ID>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<BAD>.)"
    r")"
)


def _tokenize(src: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    while pos < len(src):
        m = _TOK_RE.match(src, pos)
        if not m:
            break
        pos = m.end()
        kind = m.lastgroup
        if kind is None:
            continue
        if kind == "BAD":
            raise ValueError(f"Unexpected char: {m.group('BAD')}")
        out.append((kind, m.group(kind)))
    out.append(("EOF", ""))
    return out


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.toks = tokens
        self.i = 0

    def peek(self) -> tuple[str, str]:
        return self.toks[self.i]

    def eat(self, kind: str | None = None, val: str | None = None) -> tuple[str, str]:
        t = self.toks[self.i]
        if kind is not None and t[0] != kind:
            raise ValueError(f"Expected {kind}, got {t}")
        if val is not None and t[1] != val:
            raise ValueError(f"Expected {val}, got {t}")
        self.i += 1
        return t

    def parse(self):
        node = self.parse_let()
        if self.peek()[0] != "EOF":
            raise ValueError(f"Unexpected trailing token: {self.peek()}")
        return node

    def parse_let(self):
        if self.peek() == ("ID", "let"):
            self.eat("ID", "let")
            name = self.eat("ID")[1]
            self.eat("OP", "=")
            val = self.parse_let()
            self.eat("ID", "in")
            body = self.parse_let()
            return ("let", name, val, body)
        return self.parse_ternary()

    def parse_ternary(self):
        cond = self.parse_or()
        if self.peek() == ("OP", "?"):
            self.eat("OP", "?")
            a = self.parse_let()
            self.eat("OP", ":")
            b = self.parse_let()
            return ("tern", cond, a, b)
        return cond

    def parse_or(self):
        node = self.parse_and()
        while self.peek() == ("OP", "||"):
            self.eat()
            node = ("or", node, self.parse_and())
        return node

    def parse_and(self):
        node = self.parse_cmp()
        while self.peek() == ("OP", "&&"):
            self.eat()
            node = ("and", node, self.parse_cmp())
        return node

    def parse_cmp(self):
        node = self.parse_add()
        while self.peek()[0] == "OP" and self.peek()[1] in ("==", "!=", "<", "<=", ">", ">="):
            op = self.eat()[1]
            node = ("bin", op, node, self.parse_add())
        return node

    def parse_add(self):
        node = self.parse_mul()
        while self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            node = ("bin", op, node, self.parse_mul())
        return node

    def parse_mul(self):
        node = self.parse_unary()
        while self.peek()[0] == "OP" and self.peek()[1] in ("*", "/", "%"):
            op = self.eat()[1]
            node = ("bin", op, node, self.parse_unary())
        return node

    def parse_unary(self):
        if self.peek()[0] == "OP" and self.peek()[1] in ("-", "!"):
            op = self.eat()[1]
            return ("un", op, self.parse_unary())
        return self.parse_pow()

    def parse_pow(self):
        base = self.parse_primary()
        if self.peek() == ("OP", "**"):
            self.eat()
            return ("bin", "**", base, self.parse_unary())
        return base

    def parse_primary(self):
        kind, val = self.peek()
        if kind == "NUM":
            self.eat()
            return ("num", float(val))
        if kind == "ID":
            self.eat()
            if self.peek() == ("OP", "("):
                self.eat("OP", "(")
                args = []
                if self.peek() != ("OP", ")"):
                    args.append(self.parse_let())
                    while self.peek() == ("OP", ","):
                        self.eat("OP", ",")
                        args.append(self.parse_let())
                self.eat("OP", ")")
                return ("call", val, args)
            return ("var", val)
        if (kind, val) == ("OP", "("):
            self.eat("OP", "(")
            node = self.parse_let()
            self.eat("OP", ")")
            return node
        raise ValueError(f"Unexpected token: {self.peek()}")


def _eval(node, env: dict[str, float]) -> float:
    tag = node[0]
    if tag == "num":
        return float(node[1])
    if tag == "var":
        name = node[1]
        if name not in env:
            raise ValueError(f"Unknown variable: {name}")
        return float(env[name])
    if tag == "let":
        _, name, vnode, bnode = node
        v = _eval(vnode, env)
        env2 = dict(env)
        env2[name] = v
        return _eval(bnode, env2)
    if tag == "tern":
        _, c, a, b = node
        return _eval(a, env) if _eval(c, env) != 0.0 else _eval(b, env)
    if tag == "or":
        return 1.0 if (_eval(node[1], env) != 0.0 or _eval(node[2], env) != 0.0) else 0.0
    if tag == "and":
        return 1.0 if (_eval(node[1], env) != 0.0 and _eval(node[2], env) != 0.0) else 0.0
    if tag == "un":
        v = _eval(node[2], env)
        return -v if node[1] == "-" else (1.0 if v == 0.0 else 0.0)
    if tag == "bin":
        _, op, ln, rn = node
        a = _eval(ln, env)
        b = _eval(rn, env)
        if op == "+": return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/":
            if b == 0.0:
                raise ValueError("Division by zero")
            return a / b
        if op == "%":
            if b == 0.0:
                raise ValueError("Modulo by zero")
            return a % b
        if op == "**": return float(a ** b)
        if op == "==": return 1.0 if a == b else 0.0
        if op == "!=": return 1.0 if a != b else 0.0
        if op == "<": return 1.0 if a < b else 0.0
        if op == "<=": return 1.0 if a <= b else 0.0
        if op == ">": return 1.0 if a > b else 0.0
        if op == ">=": return 1.0 if a >= b else 0.0
    if tag == "call":
        _, fn, arg_nodes = node
        args = [_eval(a, env) for a in arg_nodes]
        if fn == "min":
            if not args:
                raise ValueError("min requires >= 1 arg")
            return min(args)
        if fn == "max":
            if not args:
                raise ValueError("max requires >= 1 arg")
            return max(args)
        if fn == "abs":
            if len(args) != 1:
                raise ValueError("abs takes 1 arg")
            return abs(args[0])
        if fn == "clamp":
            if len(args) != 3:
                raise ValueError("clamp takes 3 args")
            return max(args[1], min(args[2], args[0]))
        raise ValueError(f"Unknown function: {fn}")
    raise ValueError(f"Bad AST node: {tag}")


def eval_expr(source: str, env: dict[str, float] | None = None) -> float:
    ast_root = _Parser(_tokenize(source)).parse()
    return _eval(ast_root, dict(env or {}))
