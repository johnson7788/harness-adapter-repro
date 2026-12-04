import sys
sys.path.insert(0, '/app')
from money import round_half_up
assert round_half_up(2.675, 2) == 2.68
assert round_half_up(1.005, 2) == 1.01
assert round_half_up(0.5, 0) == 1.0
assert round_half_up(-0.5, 0) == -1.0

print('ALL PASS')
