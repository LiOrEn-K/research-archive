from pathlib import Path
import hashlib

root = Path(__file__).resolve().parent
rows = (root / 'SHA256SUMS').read_text(encoding='utf8').splitlines()
bad = []
for row in rows:
    expected, name = row.split('  ', 1)
    f = root / name
    if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != expected:
        bad.append(name)
if bad or not rows:
    raise SystemExit(f'Check failed: {bad}')
print(f'OK: {len(rows)} archived files')
