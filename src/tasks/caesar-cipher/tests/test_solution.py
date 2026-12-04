import sys
sys.path.insert(0, '/app')
from textkit import caesar
assert caesar("abc", 1) == "bcd"
assert caesar("xyz", 3) == "abc"
assert caesar("Hello, World!", 1) == "Ifmmp, Xpsme!"
assert caesar("abc", 0) == "abc"
assert caesar("Z", 1) == "A"

print('ALL PASS')
