import sys
sys.path.insert(0, '/app')
from parsekit import parse_csv
r = parse_csv("a,b\n1,2\n3,4\n")
assert r == [{"a":"1","b":"2"},{"a":"3","b":"4"}]
r2 = parse_csv('name,note\nx,"a,b"\n')
assert r2 == [{"name":"x","note":"a,b"}]
assert parse_csv("") == []
assert parse_csv("a,b\n\n1,2\n") == [{"a":"1","b":"2"}]

print('ALL PASS')
