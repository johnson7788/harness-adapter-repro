import sys
sys.path.insert(0, '/app')
from collkit import merge_intervals
assert merge_intervals([(1,3),(2,6),(8,10)]) == [(1,6),(8,10)]
assert merge_intervals([]) == []
assert merge_intervals([(5,1)]) == [(1,5)]
assert merge_intervals([(1,2),(3,4)]) == [(1,4)]
assert merge_intervals([(1,10),(2,3)]) == [(1,10)]

print('ALL PASS')
