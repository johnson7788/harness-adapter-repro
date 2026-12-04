import sys
sys.path.insert(0, '/app')
from collkit import dedupe
assert dedupe([1,2,1,3,2]) == [1,2,3]
assert dedupe([]) == []
assert dedupe(["a","a","a"]) == ["a"]
assert dedupe([1,"1",1]) == [1,"1"]

print('ALL PASS')
