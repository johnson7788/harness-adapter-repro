import sys
sys.path.insert(0, '/app')
from numkit import gcd, lcm
assert gcd(12, 18) == 6
assert gcd(-12, 18) == 6
assert gcd(0, 5) == 5
assert lcm(4, 6) == 12
assert lcm(0, 7) == 0
assert lcm(-3, 5) == 15

print('ALL PASS')
