import sys
sys.path.insert(0, '/app')
from numkit import to_base
assert to_base(0, 2) == "0"
assert to_base(5, 2) == "101"
assert to_base(255, 16) == "ff"
assert to_base(35, 36) == "z"
assert to_base(1000, 10) == "1000"

print('ALL PASS')
