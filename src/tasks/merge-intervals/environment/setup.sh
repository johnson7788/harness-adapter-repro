#!/bin/bash
set -e
mkdir -p /app
cat > /app/collkit.py <<'PYEOF'
def merge_intervals(intervals):
    if not intervals:
        return []
    ivs = sorted((min(a, b), max(a, b)) for a, b in intervals)
    out = [list(ivs[0])]
    for a, b in ivs[1:]:
        if a <= out[-1][1] - 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(x) for x in out]
PYEOF
echo setup-ok
