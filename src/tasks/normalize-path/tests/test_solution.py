import sys
sys.path.insert(0, '/app')
from pathkit import normalize
assert normalize("/a/b/../c") == "/a/c"
assert normalize("a//b/./c") == "a/b/c"
assert normalize("../a") == "../a"
assert normalize("/../a") == "/a"
assert normalize("http://x.com/a/../b") == "http://x.com/b"
assert normalize("/") == "/"

print('ALL PASS')
