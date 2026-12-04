import sys
sys.path.insert(0, '/app')
from validkit import is_email
assert is_email("a.b+c@mail.example.com")
assert not is_email("a@@b.com")
assert not is_email("a@b")
assert not is_email("a@b.c")
assert not is_email("plain")
assert is_email("x_y%z@sub.domain.org")

print('ALL PASS')
