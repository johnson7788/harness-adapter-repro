import sys
sys.path.insert(0, '/app')
from textkit import slugify
assert slugify("Hello World") == "hello-world"
assert slugify("  Foo__Bar  ") == "foo-bar"
assert slugify("a---b") == "a-b"
assert slugify("Py3.12 is GREAT") == "py3-12-is-great"
assert slugify("") == ""
assert slugify("!!!") == ""

print('ALL PASS')
