import sys
sys.path.insert(0, '/app')
from sortkit import sort_by
xs = [3, 1, 2]
assert sort_by(xs, lambda x: x) == [1, 2, 3]
assert xs == [3, 1, 2]
assert sort_by([("b",1),("a",2)], lambda p: p[0]) == [("a",2),("b",1)]

print('ALL PASS')
