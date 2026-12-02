import ast
import operator


class ExpressionError(ValueError):
    pass


BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}


class Program:
    """Interpret a bounded subset of Python expressions. Never eval or exec model output."""
    def __init__(self, source):
        if not isinstance(source, str) or len(source) > 1000:
            raise ExpressionError('Expression must be a string of at most 1000 characters')
        self.source = source
        try:
            self.tree = ast.parse(source, mode='eval').body
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise ExpressionError('Invalid Python expression') from exc
        if sum(1 for _ in ast.walk(self.tree)) > 150:
            raise ExpressionError('Expression is too complex')

        self._check(self.tree, False)

    def _check(self, node, in_row):
        if isinstance(node, ast.Constant):
            if type(node.value) is not int or abs(node.value) > 100000:
                raise ExpressionError('Only bounded integer constants are permitted')
        elif isinstance(node, ast.Subscript):
            if not (in_row and isinstance(node.value, ast.Name) and node.value.id == 'r' and isinstance(node.slice, ast.Constant) and type(node.slice.value) is str and len(node.slice.value) <= 32):
                raise ExpressionError('Only r["field"] access is permitted')
        elif isinstance(node, ast.BinOp) and type(node.op) in BIN:
            self._check(node.left, in_row); self._check(node.right, in_row)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub, ast.UAdd)):
            self._check(node.operand, in_row)
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            for x in node.values: self._check(x, in_row)
        elif isinstance(node, ast.Compare) and all(type(x) in CMP for x in node.ops):
            for x in [node.left] + node.comparators: self._check(x, in_row)
        elif isinstance(node, ast.IfExp):
            for x in (node.test, node.body, node.orelse): self._check(x, in_row)
        elif isinstance(node, ast.Call) and not in_row and isinstance(node.func, ast.Name) and node.func.id == 'sum' and len(node.args) == 1 and not node.keywords and isinstance(node.args[0], (ast.GeneratorExp, ast.ListComp)):
            comp = node.args[0]
            if len(comp.generators) != 1:
                raise ExpressionError('Exactly one loop is allowed')
            g = comp.generators[0]
            if not (isinstance(g.target, ast.Name) and g.target.id == 'r' and isinstance(g.iter, ast.Name) and g.iter.id == 'rows' and not g.is_async):
                raise ExpressionError('Loop must be for r in rows')
            self._check(comp.elt, True)
            for x in g.ifs: self._check(x, True)
        else:
            raise ExpressionError(f'Unsupported expression: {type(node).__name__}')

    def run(self, rows):
        if len(rows) > 1000:
            raise ExpressionError('Input row limit exceeded')
        def bounded(value):
            if type(value) not in (int, bool) or abs(value) > 10**12:
                raise ExpressionError('Numeric range exceeded')
            return value
        def evaluate(n, r=None):
            if isinstance(n, ast.Constant): return n.value
            if isinstance(n, ast.Subscript): return bounded(r[n.slice.value])
            if isinstance(n, ast.BinOp): return bounded(BIN[type(n.op)](evaluate(n.left, r), evaluate(n.right, r)))
            if isinstance(n, ast.UnaryOp):
                x = evaluate(n.operand, r)
                return not x if isinstance(n.op, ast.Not) else (-x if isinstance(n.op, ast.USub) else x)
            if isinstance(n, ast.BoolOp):
                for item in n.values:
                    value = evaluate(item, r)
                    if isinstance(n.op, ast.And) and not value: return value
                    if isinstance(n.op, ast.Or) and value: return value
                return value
            if isinstance(n, ast.Compare):
                left = evaluate(n.left, r)
                for op, right in zip(n.ops, n.comparators):
                    right = evaluate(right, r)
                    if not CMP[type(op)](left, right): return False
                    left = right
                return True
            if isinstance(n, ast.IfExp): return evaluate(n.body if evaluate(n.test, r) else n.orelse, r)
            if isinstance(n, ast.Call):
                comp = n.args[0]; filters = comp.generators[0].ifs
                return bounded(sum(evaluate(comp.elt, row) for row in rows if all(evaluate(x, row) for x in filters)))
            raise ExpressionError('Unsupported runtime node')
        try:
            return int(bounded(evaluate(self.tree)))
        except (KeyError, TypeError, OverflowError) as exc:
            raise ExpressionError(f'Expression execution failed: {exc}') from exc
