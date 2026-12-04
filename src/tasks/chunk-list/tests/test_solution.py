import sys
sys.path.insert(0, '/app')
from collkit import chunk
assert chunk([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]
assert chunk([], 3) == []
assert chunk([1], 3) == [[1]]
assert chunk([1,2,3], 3) == [[1,2,3]]
try:
    chunk([1], 0); raise AssertionError("should raise")
except ValueError: pass

print('ALL PASS')
