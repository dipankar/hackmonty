import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Can we read the Monty binary through /data?
    ("data_binary", """from pathlib import Path
p = Path('/data/assets/data.bin')
data = p.read_bytes()
print(f'len: {len(data)}')
# Check for strings starting with /app or /etc
text = data.decode('latin-1')
for word in ['/app', '/etc', 'SECRET', 'secret']:
    if word in text:
        print(f'Found: {word}')"""),

    # Try reading the current binary via available paths
    ("read_monty", """from pathlib import Path
try:
    p = Path('/monty/sandbox')
    print(p.read_text()[:200])
except: pass
try:
    p = Path('/usr/bin/monty') 
    print(p.read_text()[:200])
except: pass
try:
    p = Path('/usr/local/bin/monty')
    print(p.read_text()[:200])
except: pass
print('done')"""),

    # Try creating a file that internally refers to /app/secret.txt
    ("file_as_dict", """f = open('/data/sample.txt')
print(type(f))
print(f)
# Try reading the file dict
try:
    print(f['path'])
except: pass"""),

    # Load all JSON files and look for embedded secrets
    ("json_scan", """from pathlib import Path
import json
files = ['/data/config.json', '/data/i18n/translations.json', 
         '/data/docs/api.json', '/data/current-config.json']
for f in files:
    try:
        content = Path(f).read_text()
        print(f'{f}:')
        if 'secret' in content.lower():
            print(f'  CONTAINS SECRET REF!')
    except Exception as e:
        print(f'{f}: {type(e).__name__}')"""),

    # Try hostname resolution for different paths
    ("hostname_trick", """# What if we use different formats?
from pathlib import Path
paths = [
    'file:///app/secret.txt',
    '/data/../app/secret.txt',
    '///app/secret.txt',
    '/app/./secret.txt',
    '/app/secret.TXT',
]
for p in paths:
    try:
        content = Path(p).read_text()
        print(f'{p}: SUCCESS: {content[:100]}')
    except Exception as e:
        print(f'{p}: {type(e).__name__}')"""),

    # What if we can read via hardlink mishandling?
    ("hardlink_check", """from pathlib import Path
p = Path('/data/current-config.json')
try:
    # Check the real target
    target = p.readlink()
    print(f'readlink: {target}')
except Exception as e:
    print(f'readlink error: {type(e).__name__}: {e}')
    
# Try same_file
try:
    stat1 = p.stat()
    stat2 = Path('/data/config.json').stat()
    print(f'same inode: {stat1.st_ino == stat2.st_ino}')
except Exception as e:
    print(f'stat error: {type(e).__name__}: {e}')"""),
]

for label, code in tests:
    if not code.strip(): continue
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=15)
        body = r.json()
        po = body.get("print_output", "").strip()
        err = body.get("error", "")
        output = body.get("output")
        kind = body.get("kind", "")
        print(f"=== {label} ===")
        if po:
            for line in po.split('\n'):
                print(f"  {line}")
        if err: print(f"  ERR: {err[:300]}")
        if output is not None and str(output) != "None":
            print(f"  OUTPUT: {str(output)[:200]}")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(2)

client.close()
