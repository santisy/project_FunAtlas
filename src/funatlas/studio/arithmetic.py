"""A bounded language for replaying numerical claims. No code execution or name lookup."""

import ast
import math
import operator
import re
from collections.abc import Callable
from fractions import Fraction

_OPERATIONS: dict[type[ast.operator], Callable[[Fraction, Fraction], Fraction | int]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_RELATIONS: dict[type[ast.cmpop], Callable[[Fraction, Fraction], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.GtE: operator.ge,
    ast.Gt: operator.gt,
}


def _value(node: ast.expr) -> Fraction:
    match node:
        case ast.Constant(value=v) if type(v) is int and v <= 1_000_000_000:
            return Fraction(v)
        case ast.UnaryOp(op=ast.USub(), operand=x):
            return -_value(x)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATIONS:
            result = Fraction(_OPERATIONS[type(op)](_value(left), _value(right)))
            if max(result.numerator.bit_length(), result.denominator.bit_length()) <= 128:
                return result
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            if len(args) == 1 and name in {"floor", "ceil", "abs"}:
                x1 = _value(args[0])
                if name == "abs":
                    return abs(x1)
                return Fraction(math.floor(x1) if name == "floor" else math.ceil(x1))
            if len(args) == 2 and name in {"min", "max", "gcd"}:
                a, b = map(_value, args)
                if name == "min":
                    return min(a, b)
                if name == "max":
                    return max(a, b)
                if a.denominator == b.denominator == 1:
                    return Fraction(math.gcd(int(a), int(b)))
    raise ValueError("Unsupported arithmetic")


def _parse(expression: str) -> tuple[ast.Compare, list[Fraction]]:
    """Check the stated comparison exactly. This cannot verify the meaning of an operand."""
    if not re.fullmatch(r"[a-z0-9 (),+*/%!=<>-]{3,120}", expression):
        raise ValueError("Expected a short arithmetic comparison")
    try:
        tree = ast.parse(expression.strip(), mode="eval").body
        if (
            isinstance(tree, ast.Compare)
            and len(tree.ops) <= 4
            and all(type(op) in _RELATIONS for op in tree.ops)
            and sum(1 for _ in ast.walk(tree)) <= 60
        ):
            terms = [_value(tree.left), *map(_value, tree.comparators)]
            return tree, terms
    except (SyntaxError, ArithmeticError, RecursionError) as err:
        raise ValueError("Invalid arithmetic") from err
    raise ValueError("Expected a bounded comparison")


def evaluate(expression: str) -> bool:
    """Check the stated comparison exactly. This cannot verify the meaning of an operand."""
    tree, terms = _parse(expression)
    return all(_RELATIONS[type(op)](terms[i], terms[i + 1]) for i, op in enumerate(tree.ops))


def show(expression: str) -> str:
    """Render the actual rational results of a true comparison using the same interpreter."""
    tree, terms = _parse(expression)
    if not evaluate(expression):
        raise ValueError("Cannot present a failed check")
    symbols = {ast.Lt: "<", ast.LtE: "<=", ast.Eq: "=", ast.NotEq: "!=", ast.Gt: ">", ast.GtE: ">="}
    text = str(terms[0])
    for op, value in zip(tree.ops, terms[1:], strict=True):
        text += " " + symbols[type(op)] + " " + str(value)
    if not any(isinstance(t, (ast.BinOp, ast.Call)) for t in ast.walk(tree)):
        return text
    return f"{expression} ({text})"
