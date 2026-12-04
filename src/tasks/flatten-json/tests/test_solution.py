import sys
sys.path.insert(0, '/app')
from parsekit import flatten
assert flatten({"a": {"b": 1}}) == {"a.b": 1}
assert flatten({"a": [1, 2]}) == {"a.0": 1, "a.1": 2}
assert flatten({"a": {"b": [{"c": 2}]}}) == {"a.b.0.c": 2}
assert flatten({}) == {}
assert flatten({"x": 1}) == {"x": 1}

print('ALL PASS')
