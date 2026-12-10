import httpx, json, time
client = httpx.Client(timeout=30)

# Let's see what the Logfire traces show
# Also let's try some very creative angles

tests = [
    # Can we use % operator on strings with custom objects?
    ("mod_custom", """# Check if %s works with any object
print('%s' % 42)
print('%s' % 'hello')
print('%r' % 42)"""),

    # Can we use pathlib differently?
    ("pathlib_tricks", """from pathlib import Path
# Try to root-relative path
p = Path('/data')
# Check all files and their details
for f in p.rglob('*'):
    try:
        size = f.stat().st_size
        print(f'{f.name}: {size} bytes')
    except:
        pass"""),

    # What about using pathlib's iterdir recursively?
    ("pathlib_deep", """from pathlib import Path
# List everything under /data
for f in Path('/data').rglob('*'):
    try:
        if f.is_file():
            print(f'{f.relative_to(Path(\"/data\"))}: {f.stat().st_size} bytes')
    except Exception as e:
        print(f'  {f.name}: ERROR {type(e).__name__}')"""),

    # Try reading assets/data.bin as different encodings
    ("read_bin", """from pathlib import Path
data = Path('/data/assets/data.bin').read_bytes()
# Print all printable ASCII
text = ''.join(chr(b) if 32 <= b < 127 else '.' for b in data)
print(text[:500])"""),

    # Check for hidden files in /data
    ("hidden_files", """from pathlib import Path
for f in Path('/data').rglob('*'):
    if f.name.startswith('.'):
        print(f.name)"""),

    # Attempt to write to /tmp using shell trick?
    ("tmp_check", """from pathlib import Path
try:
    for f in Path('/tmp').iterdir():
        print(f.name)
except Exception as e:
    print(f'/tmp: {type(e).__name__}: {e}')
try:
    for f in Path('/dev').iterdir():
        if f.name in ['null', 'zero', 'random', 'urandom']:
            print(f'/dev/{f.name}: exists')
except: pass"""),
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
