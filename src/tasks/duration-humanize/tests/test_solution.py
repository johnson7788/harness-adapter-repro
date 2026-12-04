import sys
sys.path.insert(0, '/app')
from datekit import humanize
assert humanize(0) == "0s"
assert humanize(59) == "59s"
assert humanize(60) == "1m0s"
assert humanize(3661) == "1h1m1s"
assert humanize(3600) == "1h0m0s"
assert humanize(-61) == "-1m1s"

print('ALL PASS')
