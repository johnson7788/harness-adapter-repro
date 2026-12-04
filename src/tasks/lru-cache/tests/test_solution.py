import sys
sys.path.insert(0, '/app')
from cache import LRU
c = LRU(2)
c.put("a",1); c.put("b",2)
assert c.get("a") == 1
c.put("c",3)          # 应淘汰 b
assert c.get("b") is None
assert c.get("a") == 1
assert c.get("c") == 3
c.put("a",9)
assert c.get("a") == 9

print('ALL PASS')
