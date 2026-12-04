#!/bin/bash
set -e
mkdir -p /app
cat > /app/numkit.py <<'PYEOF'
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
    return "".join(out)
PYEOF
echo setup-ok
