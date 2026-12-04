import sys
sys.path.insert(0, '/app')
from enckit import hexdump
assert hexdump(b"\x00\x01\x02")[0] == "000000 00 01 02"
assert len(hexdump(bytes(range(32)))) == 2
assert hexdump(b"") == []

print('ALL PASS')
