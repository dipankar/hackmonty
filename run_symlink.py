import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # Check current-config symlink
    ("symlink_check", """from pathlib import Path
p = Path('/data/current-config.json')
print(f'is_symlink: {p.is_symlink()}')
print(f'resolve: {p.resolve()}')
print(f'content: {p.read_text()}')"""),
    
    # Try reading symlink target
    ("symlink_target", """from pathlib import Path
p = Path('/data/current-config.json')
resolved = p.resolve()
# Try reading the resolved path directly
try:
    content = Path(resolved).read_text()
    print(f'resolved content: {content}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')
# Also try the parent
print(f'parent: {resolved.parent}')
try:
    for f in resolved.parent.iterdir():
        print(f'  {f.name}')
except Exception as e:
    print(f'  dir error: {e}')"""),
    
    # json.loads with object_hook
    ("json_hook", """import json
def my_hook(d):
    print(f'hook called: {d}')
    return d
try:
    result = json.loads('{"a": 1, "b": 2}', object_hook=my_hook)
    print(f'result: {result}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # re.sub with function
    ("re_sub_fn", """import re
def upper(m):
    return m.group(0).upper()
try:
    result = re.sub(r'hello', upper, 'hello world')
    print(f'result: {result}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Can we use f-string to format anything useful?
    ("fstring_format", """# f-string with format spec
x = 42
print(f'{x:b}')
print(f'{x:x}')
print(f'{x:010d}')"""),
    
    # Test if we can read from stdin
    ("stdin_read", """import sys
try:
    data = sys.stdin.read()
    print(f'stdin: {data}')
except Exception as e:
    print(f'stdin error: {type(e).__name__}: {e}')"""),
    
    # Try printing repr of various objects for info leak
    ("repr_leak", """import os
print(repr(os.environ))
print(repr(type(1)))
print(repr(print))"""),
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
        kind = body.get("kind", "")
        print(f"=== {label} ===")
        if po:
            for line in po.split('\n'):
                print(f"  {line}")
        if err: print(f"  ERR: {err[:300]}")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(2)

client.close()
