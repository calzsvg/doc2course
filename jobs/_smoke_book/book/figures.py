from bookfig import Fig, C

f = Fig(600, 110)
X = lambda v: 60 + (v - 9) * 68
f.arrow(30, 60, 570, 60, color=C.gray)
for v in (10, 11, 15): f.dot(X(v), 60, C.blue, 6); f.text(X(v), 84, v, 14)
f.line(X(12), 34, X(12), 74, C.red, 2.2); f.text(X(12), 20, '평균 12', 14, color=C.red, weight=700)
f.save('mean.svg')
