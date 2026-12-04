import sys
sys.path.insert(0, '/app')
from collkit import group_by
r = group_by([1,2,3,4,5,6], lambda x: x % 2)
assert r == {1: [1,3,5], 0: [2,4,6]}
r2 = group_by(["aa","ab","ba"], lambda s: s[0])
assert r2 == {"a": ["aa","ab"], "b": ["ba"]}
assert group_by([], str) == {}

print('ALL PASS')
