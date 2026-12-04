import sys
sys.path.insert(0, '/app')
from numkit import median, percentile
assert median([3, 1, 2]) == 2.0
assert median([4, 1, 3, 2]) == 2.5
assert percentile([1, 2, 3, 4, 5], 50) == 3.0
assert percentile([1, 2, 3, 4, 5], 0) == 1.0
assert percentile([1, 2, 3, 4, 5], 100) == 5.0
assert percentile([1, 2], 25) == 1.25

print('ALL PASS')
