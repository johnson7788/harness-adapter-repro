#!/bin/bash
set -e
mkdir -p /app
cat > /app/money.py <<'PYEOF'
def split_money(total_cents: int, n: int):
    if n <= 0:
        raise ValueError("n must be positive")
    base, rem = divmod(total_cents, n)
    return [base for i in range(n)]
PYEOF
echo setup-ok
