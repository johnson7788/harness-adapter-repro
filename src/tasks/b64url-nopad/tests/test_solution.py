import sys
sys.path.insert(0, '/app')
from enckit import b64url_encode
assert b64url_encode(b"hello") == "aGVsbG8"
assert b64url_encode(b"") == ""
assert b64url_encode(b"\xfb\xff") == "-_8"

print('ALL PASS')
