import sys
sys.path.insert(0, '/app')
from datekit import weekday_of
assert weekday_of("2024-01-01") == "Mon"
assert weekday_of("2024-01-07") == "Sun"
assert weekday_of("2024-02-29") == "Thu"
try:
    weekday_of("2024-13-01"); raise AssertionError("should raise")
except ValueError: pass

print('ALL PASS')
