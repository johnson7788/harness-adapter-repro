#!/bin/bash
set -e
mkdir -p /app
cat > /app/enckit.py <<'PYEOF'
def hexdump(data: bytes):
    lines = []
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        lines.append(f"{off:x} " + " ".join(f"{b:02x}" for b in chunk))
    return lines
PYEOF
echo setup-ok
