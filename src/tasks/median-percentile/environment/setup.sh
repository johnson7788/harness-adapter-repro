#!/bin/bash
set -e
mkdir -p /app
cat > /app/numkit.py <<'PYEOF'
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
    pos = len(s) * q / 100.0
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] + (s[hi] - s[lo]) * frac
PYEOF
echo setup-ok
