#!/bin/bash
set -e
mkdir -p /app
cat > /app/parsekit.py <<'PYEOF'
import csv
import io


def parse_csv(text: str):
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    header = [h.strip() for h in rows[0]]
    return [dict(zip(header, r)) for r in rows]
PYEOF
echo setup-ok
