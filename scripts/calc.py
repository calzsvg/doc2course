"""Recomputes the arithmetic of worked examples (claims.json `checks`; standard library only).

A check is one line of plain arithmetic, evaluated without eval():
    "(3 + 2 - 1 + 2 + 4) / 5 == 2"            must be true (== compares numbers with a 1e-9 tolerance)
    "S = [[14/5, -3/5], [-3/5, 6/5]]"          names a value for the later checks of the same claim
    "round(det(S), 2) == 3"                    rounded values are compared after round()
    "approx(sqrt(2), 1.41)"                    equal up to the shown precision (default tolerance 0.005)
Allowed: numbers, + - * / // % **, comparisons, and/or/not, lists, tuples, indexing, comprehensions and FUNCS below.

On the command line it prints values, to find the numbers of an example before writing it:
    p2v calc "S = [[2, 1.6], [1.6, 2]]" "det(S)" "[round(exp(z/4), 3) for z in [4, 2, 0]]"
"""
import ast, math, sys

def _dot(a, b): return sum(x * y for x, y in zip(a, b, strict=True)) if _strict else sum(x * y for x, y in zip(a, b))
try:
    zip([], [], strict=True); _strict = True
except TypeError:
    _strict = False

def _T(a): return [list(r) for r in zip(*a)]
def _matmul(a, b): return [[_dot(r, c) for c in _T(b)] for r in a] if isinstance(b[0], (list, tuple)) else [_dot(r, b) for r in a]
def _det(a):
    if len(a) == 1: return a[0][0]
    return sum((-1) ** j * a[0][j] * _det([r[:j] + r[j + 1:] for r in map(list, a[1:])]) for j in range(len(a)))
def _mean(a): return sum(a) / len(a)
def _approx(a, b, tol=0.005): return _same(a, b, tol)
def _range(*a):
    r = range(*a)
    if len(r) > 100000: raise ValueError('range too long')
    return r

FUNCS = {'abs': abs, 'round': round, 'sum': sum, 'min': min, 'max': max, 'len': len, 'sorted': sorted, 'range': _range, 'zip': zip,
         'enumerate': enumerate, 'all': all, 'any': any, 'int': int, 'set': set,
         'sqrt': math.sqrt, 'exp': math.exp, 'log': math.log, 'log2': math.log2, 'log10': math.log10, 'sin': math.sin, 'cos': math.cos,
         'tan': math.tan, 'atan2': math.atan2, 'floor': math.floor, 'ceil': math.ceil, 'factorial': math.factorial, 'comb': math.comb,
         'gcd': math.gcd, 'dot': _dot, 'matmul': _matmul, 'T': _T, 'det': _det, 'mean': _mean, 'approx': _approx}
CONSTS = {'pi': math.pi, 'e': math.e, 'inf': math.inf, 'True': True, 'False': False}

def _same(a, b, tol=1e-9):
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b or abs(a - b) <= tol * (max(1.0, abs(a), abs(b)) if tol < 1e-6 else 1 + 1e-9)
    return a == b

_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}
_CMP = {ast.Eq: _same, ast.NotEq: lambda a, b: not _same(a, b), ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a < b or _same(a, b),
        ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a > b or _same(a, b), ast.In: lambda a, b: any(_same(a, x) for x in b)}

def _bind(target, value, env):
    if isinstance(target, ast.Name): env[target.id] = value; return
    if isinstance(target, (ast.Tuple, ast.List)):
        vals = list(value)
        if len(vals) != len(target.elts): raise ValueError('cannot unpack')
        for t, v in zip(target.elts, vals): _bind(t, v, env)
        return
    raise ValueError('unsupported assignment')

def _ev(n, env):
    go = lambda x: _ev(x, env)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str, bool)): return n.value
    if isinstance(n, ast.Name):
        for d in (env, CONSTS):
            if n.id in d: return d[n.id]
        raise ValueError(f'unknown name {n.id}')
    if isinstance(n, ast.BinOp):
        a, b = go(n.left), go(n.right)
        if isinstance(n.op, ast.Pow):
            if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or abs(b) > 2000: raise ValueError('power out of range')
            return a ** b
        if type(n.op) in _BIN:
            if not all(isinstance(x, (int, float)) for x in (a, b)): raise ValueError('arithmetic needs numbers (use dot/matmul for lists)')
            return _BIN[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp):
        v = go(n.operand)
        if isinstance(n.op, ast.USub): return -v
        if isinstance(n.op, ast.UAdd): return +v
        if isinstance(n.op, ast.Not): return not v
    if isinstance(n, ast.BoolOp):
        vals = [go(v) for v in n.values]
        return all(vals) if isinstance(n.op, ast.And) else any(vals)
    if isinstance(n, ast.Compare):
        left = go(n.left)
        for op, r in zip(n.ops, n.comparators):
            if type(op) not in _CMP: raise ValueError('unsupported comparison')
            right = go(r)
            if not _CMP[type(op)](left, right): return False
            left = right
        return True
    if isinstance(n, (ast.List, ast.Tuple)): return [go(x) for x in n.elts]
    if isinstance(n, ast.Set): return [go(x) for x in n.elts]
    if isinstance(n, ast.Subscript):
        if isinstance(n.slice, ast.Slice):
            lo, hi, st = (go(x) if x is not None else None for x in (n.slice.lower, n.slice.upper, n.slice.step))
            return go(n.value)[lo:hi:st]
        return go(n.value)[go(n.slice)]
    if isinstance(n, ast.IfExp): return go(n.body) if go(n.test) else go(n.orelse)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
        return FUNCS[n.func.id](*[go(a) for a in n.args])
    if isinstance(n, (ast.ListComp, ast.GeneratorExp)):
        out = []
        def loop(k, env2):
            if k == len(n.generators): out.append(_ev(n.elt, env2)); return
            g = n.generators[k]
            for v in _ev(g.iter, env2):
                e3 = dict(env2); _bind(g.target, v, e3)
                if all(_ev(c, e3) for c in g.ifs): loop(k + 1, e3)
        loop(0, dict(env)); return out
    raise ValueError(f'not allowed: {type(n).__name__}')

def run_checks(checks):
    """[(ok, text, detail)] for a claim's list of checks. An assignment is ok when it evaluates."""
    env, out = {}, []
    for c in checks:
        try:
            tree = ast.parse(str(c).strip(), mode='exec').body
            if len(tree) != 1: raise ValueError('one expression per check')
            st = tree[0]
            if isinstance(st, ast.Assign) and len(st.targets) == 1:
                _bind(st.targets[0], _ev(st.value, env), env); out.append((True, c, 'set')); continue
            if not isinstance(st, ast.Expr): raise ValueError('write an expression or name = expression')
            v = _ev(st.value, env)
            if not isinstance(v, bool): raise ValueError(f'is not a comparison (value {v})')
            detail = ''
            if not v and isinstance(st.value, ast.Compare):
                detail = f'left side is {_ev(st.value.left, env)}'
            out.append((v, c, detail))
        except Exception as ex:   # a check that cannot be evaluated proves nothing
            out.append((False, c, f'{type(ex).__name__}: {ex}'))
    return out

def main(lines):
    env = {}
    for c in lines:
        try:
            tree = ast.parse(c.strip(), mode='exec').body
            for st in tree:
                if isinstance(st, ast.Assign) and len(st.targets) == 1: _bind(st.targets[0], _ev(st.value, env), env)
                elif isinstance(st, ast.Expr): print(f'{ast.get_source_segment(c.strip(), st)}  ->  {_ev(st.value, env)}')
                else: raise ValueError('write an expression or name = expression')
        except Exception as ex: sys.exit(f'{c}: {type(ex).__name__}: {ex}')
    if not lines: sys.exit(__doc__)

if __name__ == '__main__': main(sys.argv[1:])
