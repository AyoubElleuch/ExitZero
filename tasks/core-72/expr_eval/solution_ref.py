import re

_TOKEN_RE = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|(\*\*|//|[+\-*/%()])|(\S))")


def _tokenize(expr: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(expr)
    while pos < n:
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            break
        num, op, bad = m.groups()
        if bad is not None:
            raise ValueError(f"unexpected character '{bad}'")
        if num is not None:
            tokens.append(("NUM", num))
        elif op is not None:
            tokens.append(("OP", op))
        pos = m.end()
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self._tokens = tokens
        self._i = 0

    def _peek(self) -> tuple[str, str] | None:
        return self._tokens[self._i] if self._i < len(self._tokens) else None

    def _consume(self) -> tuple[str, str]:
        tok = self._tokens[self._i]
        self._i += 1
        return tok

    def parse(self) -> float:
        if not self._tokens:
            raise ValueError("empty expression")
        val = self._parse_add()
        if self._peek() is not None:
            raise ValueError(f"unexpected trailing token {self._peek()}")
        return float(val)

    def _parse_add(self) -> float:
        val = self._parse_mul()
        while True:
            tok = self._peek()
            if tok and tok[0] == "OP" and tok[1] in ("+", "-"):
                self._consume()
                rhs = self._parse_mul()
                val = val + rhs if tok[1] == "+" else val - rhs
            else:
                break
        return val

    def _parse_mul(self) -> float:
        val = self._parse_unary()
        while True:
            tok = self._peek()
            if tok and tok[0] == "OP" and tok[1] in ("*", "/", "//", "%"):
                self._consume()
                rhs = self._parse_unary()
                if tok[1] == "*":
                    val = val * rhs
                elif tok[1] == "/":
                    if rhs == 0:
                        raise ValueError("division by zero")
                    val = val / rhs
                elif tok[1] == "//":
                    if rhs == 0:
                        raise ValueError("floor division by zero")
                    val = float(val // rhs)
                else:
                    if rhs == 0:
                        raise ValueError("modulo by zero")
                    val = float(val % rhs)
            else:
                break
        return val

    def _parse_unary(self) -> float:
        tok = self._peek()
        if tok and tok[0] == "OP" and tok[1] in ("+", "-"):
            self._consume()
            val = self._parse_unary()
            return val if tok[1] == "+" else -val
        return self._parse_power()

    def _parse_power(self) -> float:
        base = self._parse_atom()
        tok = self._peek()
        if tok and tok[0] == "OP" and tok[1] == "**":
            self._consume()
            exp = self._parse_unary()
            return float(base ** exp)
        return base

    def _parse_atom(self) -> float:
        tok = self._peek()
        if tok is None:
            raise ValueError("unexpected end of expression")
        if tok[0] == "NUM":
            self._consume()
            return float(tok[1])
        if tok == ("OP", "("):
            self._consume()
            val = self._parse_add()
            closing = self._peek()
            if closing != ("OP", ")"):
                raise ValueError("missing closing parenthesis")
            self._consume()
            return val
        raise ValueError(f"unexpected token {tok}")


def eval_expr(expr: str) -> float:
    return _Parser(_tokenize(expr)).parse()
