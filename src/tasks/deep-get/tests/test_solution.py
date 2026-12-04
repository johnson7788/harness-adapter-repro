import sys
sys.path.insert(0, '/app')
from parsekit import deep_get
d = {"a": {"b": [{"c": 1}, {"c": 2}]}}
assert deep_get(d, "a.b.0.c") == 1
assert deep_get(d, "a.b.1.c") == 2
assert deep_get(d, "a.b.5.c", "x") == "x"
assert deep_get(d, "a.z") is None
assert deep_get([1,2,3], "2") == 3
assert deep_get([1,2,3], "3", "x") == "x"

print('ALL PASS')
