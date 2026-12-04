import sys
sys.path.insert(0, '/app')
from validkit import is_ipv4
assert is_ipv4("127.0.0.1")
assert is_ipv4("0.0.0.0")
assert is_ipv4("255.255.255.255")
assert not is_ipv4("256.1.1.1")
assert not is_ipv4("01.2.3.4")
assert not is_ipv4("1.2.3")
assert not is_ipv4(" 1.2.3.4")

print('ALL PASS')
