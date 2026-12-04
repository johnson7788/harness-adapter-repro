import sys
sys.path.insert(0, '/app')
from sortkit import cmp_versions
assert cmp_versions("1.10", "1.9") == 1
assert cmp_versions("1.2.3", "1.2") == 1
assert cmp_versions("1.2", "1.2.0") == 0
assert cmp_versions("0.1", "1.0") == -1

print('ALL PASS')
