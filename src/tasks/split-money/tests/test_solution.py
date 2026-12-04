import sys
sys.path.insert(0, '/app')
from money import split_money
assert split_money(100, 3) == [34, 33, 33]
assert split_money(101, 3) == [34, 34, 33]
assert sum(split_money(999, 7)) == 999
assert split_money(0, 4) == [0, 0, 0, 0]
try:
    split_money(10, 0); raise AssertionError("should raise")
except ValueError: pass

print('ALL PASS')
