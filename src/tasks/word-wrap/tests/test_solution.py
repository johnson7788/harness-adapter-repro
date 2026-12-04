import sys
sys.path.insert(0, '/app')
from textkit import wrap_words
assert wrap_words("the quick brown fox", 9) == ["the quick", "brown fox"]
assert wrap_words("a b c", 1) == ["a", "b", "c"]
assert wrap_words("", 5) == []
assert wrap_words("word", 10) == ["word"]
assert wrap_words("aa bb cc", 5) == ["aa bb", "cc"]
assert wrap_words("aaa bbb", 6) == ["aaa", "bbb"]

print('ALL PASS')
