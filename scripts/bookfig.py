"""Figures for the textbook: small SVG drawings in one consistent print style (standard library only).

Put a script at <jobs>/<job>/book/figures.py; `p2v book` runs it (with this module importable) before it builds the PDF:

    from bookfig import Fig, C
    f = Fig(640, 240)
    f.box(20, 80, 150, 60, 'data\\nmatrix X', fill=C.blue_bg, stroke=C.blue)
    f.arrow(180, 110, 250, 110, 'center')
    ax = f.axes(300, 20, 300, 190, xlim=(-3, 3), ylim=(0, 1), xticks=[-3, 0, 3], xlabel='x')
    ax.curve(lambda x: 2.718 ** (-x * x / 2)); ax.points([(0, 1)]); ax.text(0, 1, 'peak', dx=8)
    f.save('density.svg')                              # -> book/figures/density.svg

Sizes are CSS pixels; a page is about 640 wide, so draw 560-640 wide and keep text at 12 or more.
Coordinates grow to the right and down; inside axes() they are data coordinates.
"""
import html, re, os, unicodedata

class C:
    ink, gray, light, grid = '#1f2933', '#66727f', '#c9d1d9', '#e6eaee'
    blue, teal, green, orange, red, purple, yellow = '#1f6f9f', '#14748c', '#2f8f5b', '#c96a12', '#c23b3b', '#6a51a3', '#c79a00'
    blue_bg, teal_bg, green_bg, orange_bg, red_bg, purple_bg, yellow_bg, gray_bg = \
        '#e6f1f8', '#e3f2f5', '#e6f5ec', '#fdf0e2', '#fbe9e9', '#f0ecf8', '#fdf6dc', '#f3f5f7'

def width(s, size):
    """Estimated text width (Hangul and other wide characters 1 em, the rest about 0.55 em)."""
    return sum(size if unicodedata.east_asian_width(c) in 'WF' else size * .32 if c in " .,:;'|!il" else size * .57 for c in s)

n = lambda v: f'{v:.2f}'.rstrip('0').rstrip('.')

# x̃, x̂: Korean fonts have no anchor for combining marks (the tilde lands beside the letter), so such a letter gets a font that has one.
# V_M, s_d, z_{12}: a single letter with a subscript is set as one (longer names such as x_train stay as they are).
SUB = re.compile('(?<![A-Za-z0-9_])([A-Za-z\u0370-\u03ff\u1d400-\u1d7ff][\u0300-\u036f]*)_(?:\\{([^{}]+)\\}|([A-Za-z0-9\u0370-\u03ff*])(?![A-Za-z0-9_]))')
def _subs(t, size):
    out, i, low = '', 0, False
    for m in SUB.finditer(t):
        put = lambda s: (f'<tspan dy="{n(-size * .22)}">{_accents(s)}</tspan>' if low and s else _accents(s))
        out += put(t[i:m.start()] + m.group(1)) + f'<tspan dy="{n(size * .22)}" font-size="{n(size * .72)}">{_accents(m.group(2) or m.group(3))}</tspan>'; i, low = m.end(), True
    return out + (f'<tspan dy="{n(-size * .22)}">{_accents(t[i:])}</tspan>' if low and t[i:] else _accents(t[i:]))

def _accents(t): return re.sub('([A-Za-z][\u0300-\u036f]+)', r'<tspan font-family="Times New Roman, STIX Two Text, DejaVu Serif, serif">\1</tspan>', t)

class Fig:
    def __init__(self, w=640, h=260): self.w, self.h, self.out, self.heads, self.clips, self.top = w, h, [], {}, 0, []
    def add(self, s): self.out.append(s); return self
    def _dash(self, dash): return ' stroke-dasharray="6 4"' if dash is True else f' stroke-dasharray="{dash}"' if dash else ''
    def text(self, x, y, s, size=14, anchor='middle', color=C.ink, weight=400, italic=False, halo=False):
        """Text whose vertical middle is y; "\\n" starts a new line. halo: white outline, for labels on top of lines."""
        lines = str(s).split('\n'); lh = size * 1.32; y0 = y - lh * (len(lines) - 1) / 2 + size * .35
        st = (' font-style="italic"' if italic else '') + (f' font-weight="{weight}"' if weight != 400 else '') \
            + (' stroke="#fff" stroke-width="4" paint-order="stroke" stroke-linejoin="round"' if halo else '')
        for i, l in enumerate(lines): self.add(f'<text x="{n(x)}" y="{n(y0 + i * lh)}" font-size="{n(size)}" text-anchor="{anchor}" fill="{color}"{st}>{_subs(html.escape(l), size)}</text>')
        return self
    def rect(self, x, y, w, h, fill='none', stroke=C.ink, r=0, sw=1.4, dash=None, opacity=1):
        return self.add(f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" rx="{n(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{n(sw)}"{self._dash(dash)}' + (f' opacity="{opacity}"' if opacity != 1 else '') + '/>')
    def box(self, x, y, w, h, s='', fill=C.gray_bg, stroke=C.gray, size=14, color=C.ink, weight=400, r=7, dash=None):
        """A labelled box. The text shrinks (not below 11) until it fits; if it still does not fit, that is an error."""
        self.rect(x, y, w, h, fill, stroke, r, dash=dash)
        lines = str(s).split('\n')
        while size > 11 and (max(width(l, size) for l in lines) > w - 12 or len(lines) * size * 1.32 > h - 6): size -= .5
        if max(width(l, size) for l in lines) > w - 4: raise ValueError(f'box text does not fit {n(w)} px: {s!r}. Widen the box or break the line')
        return self.text(x + w / 2, y + h / 2, s, size, color=color, weight=weight) if s else self
    def circle(self, x, y, r, fill='none', stroke=C.ink, sw=1.4, dash=None, opacity=1):
        return self.add(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{n(sw)}"{self._dash(dash)}' + (f' opacity="{opacity}"' if opacity != 1 else '') + '/>')
    def dot(self, x, y, color=C.blue, r=4): return self.circle(x, y, r, color, '#fff', 1)
    def ellipse(self, x, y, rx, ry, angle=0, fill='none', stroke=C.blue, sw=1.4, opacity=1, dash=None):
        return self.add(f'<ellipse cx="{n(x)}" cy="{n(y)}" rx="{n(rx)}" ry="{n(ry)}" transform="rotate({n(angle)} {n(x)} {n(y)})" fill="{fill}" stroke="{stroke}" stroke-width="{n(sw)}"{self._dash(dash)} opacity="{opacity}"/>')
    def poly(self, pts, color=C.ink, sw=1.6, dash=None, fill='none', close=False, opacity=1, clip=''):
        d = 'M' + ' L'.join(f'{n(x)} {n(y)}' for x, y in pts) + (' Z' if close else '')
        return self.add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{n(sw)}" stroke-linejoin="round"{self._dash(dash)}{clip}' + (f' opacity="{opacity}"' if opacity != 1 else '') + '/>')
    def line(self, x1, y1, x2, y2, color=C.ink, sw=1.6, dash=None): return self.poly([(x1, y1), (x2, y2)], color, sw, dash)
    def _head(self, color):
        i = self.heads.setdefault(color, f'h{len(self.heads)}'); return f'url(#{i})'
    def arrow(self, x1, y1, x2, y2, label='', color=C.gray, sw=1.8, dash=None, both=False, size=13, dy=-11, dx=0):
        self.add(f'<line x1="{n(x1)}" y1="{n(y1)}" x2="{n(x2)}" y2="{n(y2)}" stroke="{color}" stroke-width="{n(sw)}"{self._dash(dash)} marker-end="{self._head(color)}"' + (f' marker-start="{self._head(color)}"' if both else '') + '/>')
        return self.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, label, size, color=color, halo=True) if label else self
    def matrix(self, x, y, rows, cell=34, size=14, label='', color=C.ink, highlight=()):
        """Numbers in square brackets with the top left corner at (x, y). highlight: {(row, col), ...}. Returns the right edge."""
        cols = max(len(r) for r in rows); cw = [max(cell, max(width(str(r[j]), size) for r in rows) + 12) for j in range(cols)]; W, H = sum(cw), len(rows) * cell * .8
        for sx, d in ((x, 6), (x + W, -6)): self.poly([(sx + d, y), (sx, y), (sx, y + H), (sx + d, y + H)], color, 1.6)
        for i, r in enumerate(rows):
            cx = x
            for j, v in enumerate(r):
                if (i, j) in highlight: self.rect(cx + 3, y + i * cell * .8 + 2, cw[j] - 6, cell * .8 - 4, C.yellow_bg, 'none', 3)
                self.text(cx + cw[j] / 2, y + (i + .5) * cell * .8, v, size, color=color); cx += cw[j]
        if label: self.text(x + W / 2, y + H + 14, label, size - 1, color=C.gray)
        return x + W
    def axes(self, x, y, w, h, xlim, ylim, xlabel='', ylabel='', xticks=(), yticks=(), grid=False, origin=False, equal=False):
        """A plot area; returns Axes. origin=True draws the axes through (0, 0). equal=True uses one scale for x and y."""
        return Axes(self, x, y, w, h, xlim, ylim, xlabel, ylabel, xticks, yticks, grid, origin, equal)
    def svg(self):
        defs = ''.join(f'<marker id="{i}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M0 0.8 L10 5 L0 9.2 Z" fill="{c}"/></marker>' for c, i in self.heads.items())
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(self.w)} {n(self.h)}" width="{n(self.w)}" height="{n(self.h)}" font-family="inherit">'
                + (f'<defs>{defs}</defs>' if defs else '') + '\n'.join(self.out + self.top) + '</svg>\n')
    def save(self, name):
        os.makedirs('figures', exist_ok=True)
        with open(os.path.join('figures', os.path.basename(name)), 'w', encoding='utf-8') as f: f.write(self.svg())

class Axes:
    def __init__(self, f, x, y, w, h, xlim, ylim, xlabel, ylabel, xticks, yticks, grid, origin, equal):
        self.f = f; (self.x0, self.x1), (self.y0, self.y1) = xlim, ylim
        if equal:                                          # shrink the longer side so one unit is the same length both ways
            u = min(w / (self.x1 - self.x0), h / (self.y1 - self.y0)); w2, h2 = u * (self.x1 - self.x0), u * (self.y1 - self.y0)
            x, y, w, h = x + (w - w2) / 2, y + (h - h2) / 2, w2, h2
        self.box = (x, y, w, h); f.clips += 1; self.clip = f' clip-path="url(#c{f.clips})"'
        f.add(f'<clipPath id="c{f.clips}"><rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"/></clipPath>')
        X, Y = self.X, self.Y; ax, ay = (Y(min(max(0, self.y0), self.y1)), X(min(max(0, self.x0), self.x1))) if origin else (y + h, x)
        if grid:
            for t in xticks: f.line(X(t), y, X(t), y + h, C.grid, 1)
            for t in yticks: f.line(x, Y(t), x + w, Y(t), C.grid, 1)
        f.line(x, ax, x + w, ax, C.gray, 1.3); f.line(ay, y, ay, y + h, C.gray, 1.3)
        lab = lambda t: f'{t:g}'.replace('-', '\u2212')
        for t in xticks:
            f.line(X(t), ax - 3, X(t), ax + 3, C.gray, 1.2)
            if not (origin and t == 0): f.text(X(t), ax + 13, lab(t), 12, color=C.gray)
        for t in yticks:
            f.line(ay - 3, Y(t), ay + 3, Y(t), C.gray, 1.2)
            if not (origin and t == 0): f.text(ay - 7, Y(t), lab(t), 12, 'end', C.gray)
        if xlabel: f.text(x + w, ax + (28 if xticks else 14), xlabel, 13, 'end', C.gray)
        if ylabel: f.text(ay + 7, y + 4, ylabel, 13, 'start', C.gray, halo=True); f.top.append(f.out.pop())     # above the curves
    def X(self, v): return self.box[0] + (v - self.x0) / (self.x1 - self.x0) * self.box[2]
    def Y(self, v): return self.box[1] + self.box[3] - (v - self.y0) / (self.y1 - self.y0) * self.box[3]
    def _p(self, pts): return [(self.X(a), self.Y(b)) for a, b in pts]
    def curve(self, fn, a=None, b=None, color=C.blue, sw=2, dash=None, samples=240):
        """fn: a function of x, or a list of (x, y)."""
        if callable(fn):
            a, b = self.x0 if a is None else a, self.x1 if b is None else b
            fn = [(a + (b - a) * i / samples, fn(a + (b - a) * i / samples)) for i in range(samples + 1)]
        self.f.poly(self._p(fn), color, sw, dash, clip=self.clip); return self
    def area(self, fn, a, b, color=C.blue, opacity=.18, base=0, samples=160):
        pts = [(a + (b - a) * i / samples, fn(a + (b - a) * i / samples)) for i in range(samples + 1)]
        self.f.poly(self._p([(a, base)] + pts + [(b, base)]), 'none', 0, fill=color, close=True, opacity=opacity, clip=self.clip); return self
    def points(self, pts, color=C.blue, r=4):
        for a, b in pts: self.f.dot(self.X(a), self.Y(b), color, r)
        return self
    def line(self, x1, y1, x2, y2, color=C.ink, sw=1.6, dash=None): self.f.poly(self._p([(x1, y1), (x2, y2)]), color, sw, dash, clip=self.clip); return self
    def arrow(self, x1, y1, x2, y2, label='', color=C.orange, **k): self.f.arrow(self.X(x1), self.Y(y1), self.X(x2), self.Y(y2), label, color, **k); return self
    def text(self, x, y, s, dx=0, dy=0, size=13, anchor='start', color=C.ink, **k): self.f.text(self.X(x) + dx, self.Y(y) + dy, s, size, anchor, color, halo=True, **k); return self
    def bars(self, vals, width=.7, color=C.blue):
        """[(x, height), ...]"""
        for a, v in vals: self.f.rect(self.X(a - width / 2), self.Y(max(v, 0)), self.X(a + width / 2) - self.X(a - width / 2), abs(self.Y(v) - self.Y(0)), color, 'none')
        return self
