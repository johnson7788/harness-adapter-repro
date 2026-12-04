#!/bin/bash
set -e
mkdir -p /app
cat > /app/sortkit.py <<'PYEOF'
def version_key(v: str):
    return tuple(p for p in v.split("."))


def cmp_versions(a: str, b: str) -> int:
    ka, kb = version_key(a), version_key(b)
    n = max(len(ka), len(kb))
    ka = ka + (0,) * (n - len(ka))
    kb = kb + (0,) * (n - len(kb))
    return (ka > kb) - (ka < kb)
PYEOF
echo setup-ok
