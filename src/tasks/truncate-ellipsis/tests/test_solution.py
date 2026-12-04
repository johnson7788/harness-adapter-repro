import sys
sys.path.insert(0, '/app')
from textkit import truncate
assert truncate("hello world", 8) == "hello..."
assert truncate("hi", 8) == "hi"
assert truncate("hello", 5) == "hello"
assert truncate("hello", 3) == "hel"
assert truncate("hello", 0) == ""
assert len(truncate("x" * 100, 10)) == 10

print('ALL PASS')
