import sys
sys.path.insert(0, '/app')
from ratelimit import Bucket
b = Bucket(1.0, 2)
assert b.allow(0.1) is True
assert b.allow(0.2) is True
assert b.allow(0.3) is False
assert b.allow(1.2) is True
b2 = Bucket(1.0, 2)
b2.allow(5.0)
b2.allow(105.0)
assert b2.tokens <= 2.0, b2.tokens

print('ALL PASS')
