import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # TOCTOU write-then-read race
    ("toctou_write", """from pathlib import Path
p = Path('/data/test_write.txt')
try:
    p.write_text('test content')
    print(f'write ok')
    content = p.read_text()
    print(f'read: {content}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),

    # Write to symlink
    ("toctou_symlink", """from pathlib import Path
p = Path('/data/current-config.json')
try:
    p.write_text('{"hacked": true}')
    print(f'write to symlink ok')
    content = p.read_text()
    print(f'read: {content}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Check if symlink resolution works differently
    ("symlink_check2", """from pathlib import Path
p = Path('/data/current-config.json')
print(f'symlink: {p.is_symlink()}')
resolved = p.resolve()
print(f'resolved: {resolved}')
print(f'same as orig: {str(resolved) == str(p)}')"""),
    
    # Try eval
    ("eval", """try:
    r = eval('1 + 2')
    print(f'eval: {r}')
except Exception as e:
    print(f'eval error: {type(e).__name__}: {e}')"""),
    
    # Try exec
    ("exec", """try:
    exec('x = 1 + 2')
    print('exec ok')
except Exception as e:
    print(f'exec error: {type(e).__name__}: {e}')"""),
    
    # Try compile
    ("compile", """try:
    c = compile('1 + 2', '<string>', 'eval')
    print(f'compile ok: {c}')
except Exception as e:
    print(f'compile error: {type(e).__name__}: {e}')"""),
    
    # Try to access __builtins__
    ("builtins", """try:
    print(__builtins__)
except Exception as e:
    print(f'__builtins__ error: {type(e).__name__}: {e}')"""),
    
    # Try to access __import__
    ("import_fn", """try:
    imp = __import__
    print(f'__import__: {imp}')
except Exception as e:
    print(f'__import__ error: {type(e).__name__}: {e}')"""),
    
    # Try to use getattr on builtins
    ("getattr_builtins", """import builtins
print(type(builtins))
for attr in dir(builtins):
    print(f'  {attr}')"""),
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
        output = body.get("output")
        print(f"=== {label} ===")
        if po:
            for line in po.split('\n'):
                print(f"  {line}")
        if err: print(f"  ERR: {err[:300]}")
        if output is not None and output != "None":
            print(f"  OUTPUT: {str(output)[:200]}")
            print(f"  *** INTERESTING: code returned non-None value!")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(2)

client.close()
