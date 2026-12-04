#!/usr/bin/env python3
"""
从内联规格生成 Harbor 格式任务目录。

每个 spec：
  id        任务名
  instruction  给 agent 的说明
  module    模块文件名（如 textkit.py）
  good      正确实现
  bug       (old, new) 把 good 改坏的一处替换，用于生成"待修版本"
  tests     测试文件内容（pytest 风格，但用纯 assert + main 运行，避免依赖 pytest）

生成结构：
  tasks/<id>/task.toml
  tasks/<id>/instruction.md
  tasks/<id>/environment/setup.sh   # 把坏版本铺到 /app
  tasks/<id>/tests/test_solution.py # 裸 assert，exit(1) 即失败
  tasks/<id>/tests/test.sh
  tasks/<id>/solution/solve.sh      # 写入正确版本
"""
import json
import pathlib
import textwrap

ROOT = pathlib.Path(__file__).parent

SPECS = [
    # ---------------------------------------------------------------- 文本
    dict(
        id="slugify-basic",
        instruction="实现 /app/textkit.py 的 slugify()：转小写，非字母数字替换为 -，合并连续 -，去首尾 -。",
        module="textkit.py",
        good='''\
import re


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower())
    return s.strip("-")
''',
        bug=('s = re.sub(r"[^a-z0-9]+"', 's = re.sub(r"[^a-z0-9]"'),
        tests='''\
from textkit import slugify
assert slugify("Hello World") == "hello-world"
assert slugify("  Foo__Bar  ") == "foo-bar"
assert slugify("a---b") == "a-b"
assert slugify("Py3.12 is GREAT") == "py3-12-is-great"
assert slugify("") == ""
assert slugify("!!!") == ""
''',
    ),
    dict(
        id="truncate-ellipsis",
        instruction="实现 /app/textkit.py 的 truncate()：超过 n 字符时截断并追加 ...，总长度不超过 n；n<=3 时直接硬截断。",
        module="textkit.py",
        good='''\
def truncate(text: str, n: int) -> str:
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    if n <= 3:
        return text[:n]
    return text[: n - 3] + "..."
''',
        bug=('return text[: n - 3] + "..."', 'return text[:n] + "..."'),
        tests='''\
from textkit import truncate
assert truncate("hello world", 8) == "hello..."
assert truncate("hi", 8) == "hi"
assert truncate("hello", 5) == "hello"
assert truncate("hello", 3) == "hel"
assert truncate("hello", 0) == ""
assert len(truncate("x" * 100, 10)) == 10
''',
    ),
    dict(
        id="word-wrap",
        instruction="实现 /app/textkit.py 的 wrap_words()：按 max_width 折行，不切断单词，空格分隔，返回行列表。",
        module="textkit.py",
        good='''\
def wrap_words(text: str, max_width: int) -> list:
    lines, cur = [], ""
    for w in text.split():
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= max_width:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
''',
        bug=('elif len(cur) + 1 + len(w) <= max_width:', 'elif len(cur) + len(w) <= max_width:'),
        tests='''\
from textkit import wrap_words
assert wrap_words("the quick brown fox", 9) == ["the quick", "brown fox"]
assert wrap_words("a b c", 1) == ["a", "b", "c"]
assert wrap_words("", 5) == []
assert wrap_words("word", 10) == ["word"]
assert wrap_words("aa bb cc", 5) == ["aa bb", "cc"]
assert wrap_words("aaa bbb", 6) == ["aaa", "bbb"]
''',
    ),
    dict(
        id="caesar-cipher",
        instruction="实现 /app/textkit.py 的 caesar()：只对 ASCII 字母移位，保留大小写，其它字符原样。",
        module="textkit.py",
        good='''\
def caesar(text: str, shift: int) -> str:
    out = []
    for ch in text:
        if "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 + shift) % 26 + 97))
        elif "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 + shift) % 26 + 65))
        else:
            out.append(ch)
    return "".join(out)
''',
        bug=("out.append(chr((ord(ch) - 97 + shift) % 26 + 97))", "out.append(chr((ord(ch) - 97 + shift) % 26))"),
        tests='''\
from textkit import caesar
assert caesar("abc", 1) == "bcd"
assert caesar("xyz", 3) == "abc"
assert caesar("Hello, World!", 1) == "Ifmmp, Xpsme!"
assert caesar("abc", 0) == "abc"
assert caesar("Z", 1) == "A"
''',
    ),
    # ---------------------------------------------------------------- 数值
    dict(
        id="roman-numerals",
        instruction="实现 /app/numkit.py 的 to_roman()：1..3999 的整数转罗马数字。",
        module="numkit.py",
        good='''\
VALS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
        (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
        (5, "V"), (4, "IV"), (1, "I")]


def to_roman(n: int) -> str:
    if not 1 <= n <= 3999:
        raise ValueError("out of range")
    out = []
    for v, s in VALS:
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)
''',
        bug=('(9, "IX"),', '(9, "XI"),'),
        tests='''\
from numkit import to_roman
assert to_roman(1) == "I"
assert to_roman(4) == "IV"
assert to_roman(9) == "IX"
assert to_roman(14) == "XIV"
assert to_roman(1994) == "MCMXCIV"
assert to_roman(3999) == "MMMCMXCIX"
''',
    ),
    dict(
        id="base-convert",
        instruction="实现 /app/numkit.py 的 to_base()：把非负整数转成 2..36 进制字符串（小写）。",
        module="numkit.py",
        good='''\
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def to_base(n: int, base: int) -> str:
    if not 2 <= base <= 36:
        raise ValueError("bad base")
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "0"
    out = []
    while n:
        out.append(DIGITS[n % base])
        n //= base
    return "".join(reversed(out))
''',
        bug=('return "".join(reversed(out))', 'return "".join(out)'),
        tests='''\
from numkit import to_base
assert to_base(0, 2) == "0"
assert to_base(5, 2) == "101"
assert to_base(255, 16) == "ff"
assert to_base(35, 36) == "z"
assert to_base(1000, 10) == "1000"
''',
    ),
    dict(
        id="gcd-lcm",
        instruction="实现 /app/numkit.py 的 gcd() 与 lcm()：支持任意整数，lcm 用 a//gcd*b 防止溢出。",
        module="numkit.py",
        good='''\
def gcd(a: int, b: int) -> int:
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def lcm(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return abs(a) // gcd(a, b) * abs(b)
''',
        bug=("a, b = b, a % b", "a, b = b, a // b"),
        tests='''\
from numkit import gcd, lcm
assert gcd(12, 18) == 6
assert gcd(-12, 18) == 6
assert gcd(0, 5) == 5
assert lcm(4, 6) == 12
assert lcm(0, 7) == 0
assert lcm(-3, 5) == 15
''',
    ),
    dict(
        id="median-percentile",
        instruction="实现 /app/numkit.py 的 median() 与 percentile()：percentile 用线性插值（同 numpy 默认）。",
        module="numkit.py",
        good='''\
def median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        raise ValueError("empty")
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def percentile(xs, q: float) -> float:
    if not xs:
        raise ValueError("empty")
    s = sorted(xs)
    if len(s) == 1:
        return float(s[0])
    pos = (len(s) - 1) * q / 100.0
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] + (s[hi] - s[lo]) * frac
''',
        bug=("pos = (len(s) - 1) * q / 100.0", "pos = len(s) * q / 100.0"),
        tests='''\
from numkit import median, percentile
assert median([3, 1, 2]) == 2.0
assert median([4, 1, 3, 2]) == 2.5
assert percentile([1, 2, 3, 4, 5], 50) == 3.0
assert percentile([1, 2, 3, 4, 5], 0) == 1.0
assert percentile([1, 2, 3, 4, 5], 100) == 5.0
assert percentile([1, 2], 25) == 1.25
''',
    ),
    # ---------------------------------------------------------------- 集合 / 区间
    dict(
        id="chunk-list",
        instruction="实现 /app/collkit.py 的 chunk()：把列表切成大小 n 的块，最后一块可短；n<=0 抛 ValueError。",
        module="collkit.py",
        good='''\
def chunk(xs, n):
    if n <= 0:
        raise ValueError("n must be positive")
    return [xs[i:i + n] for i in range(0, len(xs), n)]
''',
        bug=("range(0, len(xs), n)", "range(0, len(xs) - n, n)"),
        tests='''\
from collkit import chunk
assert chunk([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]
assert chunk([], 3) == []
assert chunk([1], 3) == [[1]]
assert chunk([1,2,3], 3) == [[1,2,3]]
try:
    chunk([1], 0); raise AssertionError("should raise")
except ValueError: pass
''',
    ),
    dict(
        id="merge-intervals",
        instruction="实现 /app/collkit.py 的 merge_intervals()：合并重叠或相邻闭区间，返回按起点排序的新列表。",
        module="collkit.py",
        good='''\
def merge_intervals(intervals):
    if not intervals:
        return []
    ivs = sorted((min(a, b), max(a, b)) for a, b in intervals)
    out = [list(ivs[0])]
    for a, b in ivs[1:]:
        if a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(x) for x in out]
''',
        bug=("if a <= out[-1][1] + 1:", "if a <= out[-1][1] - 1:"),
        tests='''\
from collkit import merge_intervals
assert merge_intervals([(1,3),(2,6),(8,10)]) == [(1,6),(8,10)]
assert merge_intervals([]) == []
assert merge_intervals([(5,1)]) == [(1,5)]
assert merge_intervals([(1,2),(3,4)]) == [(1,4)]
assert merge_intervals([(1,10),(2,3)]) == [(1,10)]
''',
    ),
    dict(
        id="group-by-key",
        instruction="实现 /app/collkit.py 的 group_by()：按 key 函数分组，保持首次出现顺序，返回 dict[str, list]。",
        module="collkit.py",
        good='''\
def group_by(items, key):
    out = {}
    for it in items:
        out.setdefault(key(it), []).append(it)
    return out
''',
        bug=("out.setdefault(key(it), []).append(it)", "out.setdefault(it, []).append(key(it))"),
        tests='''\
from collkit import group_by
r = group_by([1,2,3,4,5,6], lambda x: x % 2)
assert r == {1: [1,3,5], 0: [2,4,6]}
r2 = group_by(["aa","ab","ba"], lambda s: s[0])
assert r2 == {"a": ["aa","ab"], "b": ["ba"]}
assert group_by([], str) == {}
''',
    ),
    dict(
        id="dedupe-stable",
        instruction="实现 /app/collkit.py 的 dedupe()：去重但保留首次出现顺序（元素可哈希）。",
        module="collkit.py",
        good='''\
def dedupe(xs):
    seen = set()
    out = []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
''',
        bug=("if x not in seen:", "if x in seen:"),
        tests='''\
from collkit import dedupe
assert dedupe([1,2,1,3,2]) == [1,2,3]
assert dedupe([]) == []
assert dedupe(["a","a","a"]) == ["a"]
assert dedupe([1,"1",1]) == [1,"1"]
''',
    ),
    # ---------------------------------------------------------------- 日期 / 时间
    dict(
        id="duration-humanize",
        instruction="实现 /app/datekit.py 的 humanize()：把秒数转成 1h2m3s 形式，省略前导 0 段，0 秒返回 0s。",
        module="datekit.py",
        good='''\
def humanize(sec: int) -> str:
    sec = int(sec)
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    out = ""
    if h:
        out += f"{h}h"
    if m or h:
        out += f"{m}m"
    out += f"{s}s"
    return sign + out
''',
        bug=("if m or h:", "if m:"),
        tests='''\
from datekit import humanize
assert humanize(0) == "0s"
assert humanize(59) == "59s"
assert humanize(60) == "1m0s"
assert humanize(3661) == "1h1m1s"
assert humanize(3600) == "1h0m0s"
assert humanize(-61) == "-1m1s"
''',
    ),
    dict(
        id="iso-weekday",
        instruction="实现 /app/datekit.py 的 weekday_of()：接受 YYYY-MM-DD，返回 Mon..Sun；非法输入抛 ValueError。",
        module="datekit.py",
        good='''\
import datetime

NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def weekday_of(s: str) -> str:
    d = datetime.date.fromisoformat(s)
    return NAMES[d.weekday()]
''',
        bug=("return NAMES[d.weekday()]", "return NAMES[d.isoweekday()]"),
        tests='''\
from datekit import weekday_of
assert weekday_of("2024-01-01") == "Mon"
assert weekday_of("2024-01-07") == "Sun"
assert weekday_of("2024-02-29") == "Thu"
try:
    weekday_of("2024-13-01"); raise AssertionError("should raise")
except ValueError: pass
''',
    ),
    # ---------------------------------------------------------------- 解析 / CSV / JSON
    dict(
        id="csv-parse",
        instruction="实现 /app/parsekit.py 的 parse_csv()：解析逗号分隔文本为 dict 列表，支持双引号包裹含逗号的字段，首行为表头，忽略空行。",
        module="parsekit.py",
        good='''\
import csv
import io


def parse_csv(text: str):
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    header = [h.strip() for h in rows[0]]
    return [dict(zip(header, [c.strip() for c in r])) for r in rows[1:]]
''',
        bug=("return [dict(zip(header, [c.strip() for c in r])) for r in rows[1:]]",
             "return [dict(zip(header, r)) for r in rows]"),
        tests='''\
from parsekit import parse_csv
r = parse_csv("a,b\\n1,2\\n3,4\\n")
assert r == [{"a":"1","b":"2"},{"a":"3","b":"4"}]
r2 = parse_csv('name,note\\nx,"a,b"\\n')
assert r2 == [{"name":"x","note":"a,b"}]
assert parse_csv("") == []
assert parse_csv("a,b\\n\\n1,2\\n") == [{"a":"1","b":"2"}]
''',
    ),
    dict(
        id="deep-get",
        instruction="实现 /app/parsekit.py 的 deep_get()：按 'a.b.0.c' 取值，缺失返回 default，不抛异常。",
        module="parsekit.py",
        good='''\
def deep_get(obj, path: str, default=None):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            if part not in cur:
                return default
            cur = cur[part]
        elif isinstance(cur, list):
            if not part.isdigit():
                return default
            i = int(part)
            if i >= len(cur) or i < -len(cur):
                return default
            cur = cur[i]
        else:
            return default
    return cur
''',
        bug=("if i >= len(cur) or i < -len(cur):", "if i > len(cur):"),
        tests='''\
from parsekit import deep_get
d = {"a": {"b": [{"c": 1}, {"c": 2}]}}
assert deep_get(d, "a.b.0.c") == 1
assert deep_get(d, "a.b.1.c") == 2
assert deep_get(d, "a.b.5.c", "x") == "x"
assert deep_get(d, "a.z") is None
assert deep_get([1,2,3], "2") == 3
assert deep_get([1,2,3], "3", "x") == "x"
''',
    ),
    dict(
        id="flatten-json",
        instruction="实现 /app/parsekit.py 的 flatten()：把嵌套 dict 拍平成 'a.b.c' 键，列表用下标 'a.0'，叶子为标量。",
        module="parsekit.py",
        good='''\
def flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            out.update(flatten(v, key))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            key = f"{prefix}.{i}" if prefix else str(i)
            out.update(flatten(v, key))
    else:
        out[prefix] = obj
    return out
''',
        bug=("for i, v in enumerate(obj):", "for i, v in enumerate(obj[:-1]):"),
        tests='''\
from parsekit import flatten
assert flatten({"a": {"b": 1}}) == {"a.b": 1}
assert flatten({"a": [1, 2]}) == {"a.0": 1, "a.1": 2}
assert flatten({"a": {"b": [{"c": 2}]}}) == {"a.b.0.c": 2}
assert flatten({}) == {}
assert flatten({"x": 1}) == {"x": 1}
''',
    ),
    # ---------------------------------------------------------------- 校验
    dict(
        id="validate-email",
        instruction="实现 /app/validkit.py 的 is_email()：本地部分允许字母数字 . _ % + -，域名至少两级且后缀 >=2 字母；不允许多个 @。",
        module="validkit.py",
        good='''\
import re

PAT = re.compile(r"^[A-Za-z0-9._%+\\-]+@[A-Za-z0-9\\-]+(\\.[A-Za-z0-9\\-]+)*\\.[A-Za-z]{2,}$")


def is_email(s: str) -> bool:
    if s.count("@") != 1 or len(s) > 254:
        return False
    return bool(PAT.match(s))
''',
        bug=('\\.[A-Za-z]{2,}$', '\\.[A-Za-z]{1,}$'),
        tests='''\
from validkit import is_email
assert is_email("a.b+c@mail.example.com")
assert not is_email("a@@b.com")
assert not is_email("a@b")
assert not is_email("a@b.c")
assert not is_email("plain")
assert is_email("x_y%z@sub.domain.org")
''',
    ),
    dict(
        id="validate-ipv4",
        instruction="实现 /app/validkit.py 的 is_ipv4()：四段 0-255 十进制，不允许前导 0（除 '0' 本身），不允许空格。",
        module="validkit.py",
        good='''\
def is_ipv4(s: str) -> bool:
    parts = s.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit() or len(p) > 3:
            return False
        if len(p) > 1 and p[0] == "0":
            return False
        if int(p) > 255:
            return False
    return True
''',
        bug=("if len(p) > 1 and p[0] == \"0\":", "if len(p) > 1 and p[-1] == \"0\":"),
        tests='''\
from validkit import is_ipv4
assert is_ipv4("127.0.0.1")
assert is_ipv4("0.0.0.0")
assert is_ipv4("255.255.255.255")
assert not is_ipv4("256.1.1.1")
assert not is_ipv4("01.2.3.4")
assert not is_ipv4("1.2.3")
assert not is_ipv4(" 1.2.3.4")
''',
    ),
    # ---------------------------------------------------------------- 排序 / 版本
    dict(
        id="version-compare",
        instruction="实现 /app/sortkit.py 的 version_key() 与 cmp_versions()：1.10 > 1.9，支持任意段数，缺段补 0。",
        module="sortkit.py",
        good='''\
def version_key(v: str):
    return tuple(int(p) for p in v.split("."))


def cmp_versions(a: str, b: str) -> int:
    ka, kb = version_key(a), version_key(b)
    n = max(len(ka), len(kb))
    ka = ka + (0,) * (n - len(ka))
    kb = kb + (0,) * (n - len(kb))
    return (ka > kb) - (ka < kb)
''',
        bug=("return tuple(int(p) for p in v.split(\".\"))", "return tuple(p for p in v.split(\".\"))"),
        tests='''\
from sortkit import cmp_versions
assert cmp_versions("1.10", "1.9") == 1
assert cmp_versions("1.2.3", "1.2") == 1
assert cmp_versions("1.2", "1.2.0") == 0
assert cmp_versions("0.1", "1.0") == -1
''',
    ),
    dict(
        id="stable-sort-by",
        instruction="实现 /app/sortkit.py 的 sort_by()：按 key 升序稳定排序，不修改入参。",
        module="sortkit.py",
        good='''\
def sort_by(xs, key):
    return sorted(xs, key=key)
''',
        bug=("return sorted(xs, key=key)", "xs.sort(key=key); return xs"),
        tests='''\
from sortkit import sort_by
xs = [3, 1, 2]
assert sort_by(xs, lambda x: x) == [1, 2, 3]
assert xs == [3, 1, 2]
assert sort_by([("b",1),("a",2)], lambda p: p[0]) == [("a",2),("b",1)]
''',
    ),
    # ---------------------------------------------------------------- 编码
    dict(
        id="b64url-nopad",
        instruction="实现 /app/enckit.py 的 b64url_encode()：URL-safe base64 且去掉 = 填充。",
        module="enckit.py",
        good='''\
import base64


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")
''',
        bug=(".decode().rstrip(\"=\")", ".decode()"),
        tests='''\
from enckit import b64url_encode
assert b64url_encode(b"hello") == "aGVsbG8"
assert b64url_encode(b"") == ""
assert b64url_encode(b"\\xfb\\xff") == "-_8"
''',
    ),
    dict(
        id="hex-dump",
        instruction="实现 /app/enckit.py 的 hexdump()：每行 offset(6位16进制) + 16 字节十六进制，空格分隔。",
        module="enckit.py",
        good='''\
def hexdump(data: bytes):
    lines = []
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        lines.append(f"{off:06x} " + " ".join(f"{b:02x}" for b in chunk))
    return lines
''',
        bug=('f"{off:06x} " + " ".join(f"{b:02x}" for b in chunk)',
             'f"{off:x} " + " ".join(f"{b:02x}" for b in chunk)'),
        tests='''\
from enckit import hexdump
assert hexdump(b"\\x00\\x01\\x02")[0] == "000000 00 01 02"
assert len(hexdump(bytes(range(32)))) == 2
assert hexdump(b"") == []
''',
    ),
    # ---------------------------------------------------------------- 路径 / 金额
    dict(
        id="normalize-path",
        instruction="实现 /app/pathkit.py 的 normalize()：合并 //、处理 . 与 ..，保留开头 / 与前缀 scheme://。",
        module="pathkit.py",
        good='''\
def normalize(p: str) -> str:
    prefix = ""
    if "://" in p:
        i = p.index("://") + 3
        prefix, p = p[:i], p[i:]
    absolute = p.startswith("/")
    stack = []
    for part in p.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if stack and stack[-1] != "..":
                stack.pop()
            elif not absolute:
                stack.append("..")
            continue
        stack.append(part)
    out = "/".join(stack)
    if absolute:
        out = "/" + out
    return prefix + (out or ("/" if absolute else "."))
''',
        bug=("            if stack and stack[-1] != \"..\":\n                stack.pop()",
             "            if stack and stack[-1] != \"..\":\n                stack.append(part)"),
        tests='''\
from pathkit import normalize
assert normalize("/a/b/../c") == "/a/c"
assert normalize("a//b/./c") == "a/b/c"
assert normalize("../a") == "../a"
assert normalize("/../a") == "/a"
assert normalize("http://x.com/a/../b") == "http://x.com/b"
assert normalize("/") == "/"
''',
    ),
    dict(
        id="split-money",
        instruction="实现 /app/money.py 的 split_money()：把分为单位的总额拆成 n 份，余数从前往后每份多 1 分，总和必须相等。",
        module="money.py",
        good='''\
def split_money(total_cents: int, n: int):
    if n <= 0:
        raise ValueError("n must be positive")
    base, rem = divmod(total_cents, n)
    return [base + (1 if i < rem else 0) for i in range(n)]
''',
        bug=("return [base + (1 if i < rem else 0) for i in range(n)]",
             "return [base for i in range(n)]"),
        tests='''\
from money import split_money
assert split_money(100, 3) == [34, 33, 33]
assert split_money(101, 3) == [34, 34, 33]
assert sum(split_money(999, 7)) == 999
assert split_money(0, 4) == [0, 0, 0, 0]
try:
    split_money(10, 0); raise AssertionError("should raise")
except ValueError: pass
''',
    ),
    dict(
        id="round-half-up",
        instruction="实现 /app/money.py 的 round_half_up()：对 float 做四舍五入到 n 位小数，必须避开浮点误差（用 Decimal）。",
        module="money.py",
        good='''\
from decimal import Decimal, ROUND_HALF_UP


def round_half_up(x: float, n: int = 2) -> float:
    q = Decimal(1).scaleb(-n)
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))
''',
        bug=("return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))",
             "return round(x, n)"),
        tests='''\
from money import round_half_up
assert round_half_up(2.675, 2) == 2.68
assert round_half_up(1.005, 2) == 1.01
assert round_half_up(0.5, 0) == 1.0
assert round_half_up(-0.5, 0) == -1.0
''',
    ),
    # ---------------------------------------------------------------- 杂项
    dict(
        id="lru-cache",
        instruction="实现 /app/cache.py 的 LRU：get/put，容量满时淘汰最久未使用，get 命中要刷新顺序。",
        module="cache.py",
        good='''\
from collections import OrderedDict


class LRU:
    def __init__(self, cap: int):
        self.cap = cap
        self.d = OrderedDict()

    def get(self, k):
        if k not in self.d:
            return None
        self.d.move_to_end(k)
        return self.d[k]

    def put(self, k, v):
        if k in self.d:
            self.d.move_to_end(k)
        self.d[k] = v
        if len(self.d) > self.cap:
            self.d.popitem(last=False)
''',
        bug=("self.d.move_to_end(k)\n        return self.d[k]", "return self.d[k]"),
        tests='''\
from cache import LRU
c = LRU(2)
c.put("a",1); c.put("b",2)
assert c.get("a") == 1
c.put("c",3)          # 应淘汰 b
assert c.get("b") is None
assert c.get("a") == 1
assert c.get("c") == 3
c.put("a",9)
assert c.get("a") == 9
''',
    ),
    dict(
        id="token-bucket",
        instruction="实现 /app/ratelimit.py 的 allow()：令牌桶，rate 个/秒，burst 容量，按时间补令牌，返回 bool。",
        module="ratelimit.py",
        good='''\
class Bucket:
    def __init__(self, rate: float, burst: int):
        self.rate = rate
        self.burst = burst
        self.tokens = float(burst)
        self.last = 0.0

    def allow(self, now: float) -> bool:
        if self.last == 0.0:
            self.last = now
        self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False
''',
        bug=("self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)",
             "self.tokens = self.tokens + (now - self.last) * self.rate"),
        tests='''\
from ratelimit import Bucket
b = Bucket(1.0, 2)
assert b.allow(0.1) is True
assert b.allow(0.2) is True
assert b.allow(0.3) is False
assert b.allow(1.2) is True
b2 = Bucket(1.0, 2)
b2.allow(5.0)
b2.allow(105.0)
assert b2.tokens <= 2.0, b2.tokens
''',
    ),
]


def emit(spec: dict):
    d = ROOT / spec["id"]
    (d / "environment").mkdir(parents=True, exist_ok=True)
    (d / "tests").mkdir(parents=True, exist_ok=True)
    (d / "solution").mkdir(parents=True, exist_ok=True)

    good = spec["good"]
    old, new = spec["bug"]
    broken = good.replace(old, new, 1)
    assert broken != good, f"{spec['id']}: bug pattern not found"

    (d / "task.toml").write_text(
        '[metadata]\ncategory = "coding"\ndifficulty = "easy"\n\n'
        '[environment]\nworkdir = "/app"\nnetwork_mode = "no-network"\n\n'
        '[environment.healthcheck]\ncommand = "cd /app && bash /task_env/setup.sh"\n'
        'timeout_sec = 120.0\nretries = 1\n'
    )
    (d / "instruction.md").write_text(
        spec["instruction"]
        + "\n\n只允许修改 `/app/` 下的文件，只用标准库。\n"
        + f"自测：`cd /app && python3 /tests/test_solution.py`\n"
    )
    (d / "environment" / "setup.sh").write_text(
        "#!/bin/bash\nset -e\nmkdir -p /app\n"
        f"cat > /app/{spec['module']} <<'PYEOF'\n{broken}PYEOF\n"
        "echo setup-ok\n"
    )
    (d / "tests" / "test_solution.py").write_text(
        "import sys\nsys.path.insert(0, '/app')\n" + spec["tests"]
        + "\nprint('ALL PASS')\n"
    )
    (d / "tests" / "test.sh").write_text(
        "#!/bin/bash\nmkdir -p /logs/verifier\ncd /app\n"
        "python3 /tests/test_solution.py > /logs/verifier/test.out 2>&1\n"
        "rc=$?\n"
        "if [ $rc -eq 0 ]; then echo 1 > /logs/verifier/reward.txt; "
        "else echo 0 > /logs/verifier/reward.txt; fi\n"
        "cat /logs/verifier/test.out\nexit 0\n"
    )
    (d / "solution" / "solve.sh").write_text(
        "#!/bin/bash\nset -e\n"
        f"cat > /app/{spec['module']} <<'PYEOF'\n{good}PYEOF\n"
    )
    for p in (d / "environment" / "setup.sh", d / "tests" / "test.sh", d / "solution" / "solve.sh"):
        p.chmod(0o755)


if __name__ == "__main__":
    for s in SPECS:
        emit(s)
    print(f"generated {len(SPECS)} tasks")
    print(json.dumps([s["id"] for s in SPECS], ensure_ascii=False))