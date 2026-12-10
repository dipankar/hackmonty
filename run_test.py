import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # Coroutine frame-like attributes
    ("cr_frame", "async def f():\n pass\nc = f()\ntry:\n print(c.cr_frame)\nexcept AttributeError as e:\n print(f'cr_frame: {e}')"),
    
    ("cr_code", "async def f():\n pass\nc = f()\ntry:\n print(c.cr_code)\nexcept AttributeError:\n print('no cr_code')"),
    
    ("cr_running", "async def f():\n pass\nc = f()\ntry:\n print(c.cr_running)\nexcept AttributeError:\n print('no cr_running')"),
    
    # Test hasattr/callable
    ("hasattr coroutine", "async def f():\n pass\nc = f()\nprint(hasattr(c, 'cr_frame'))"),
    
    # Iterate over bytes
    ("bytearray", "print(bytearray(b'test'))"),
    
    # Test what sys has
    ("sys attributes", "import sys\nfor attr in ['version','platform','stdout','stderr','stdin','argv','modules']:\n try:\n  print(f'{attr}: {getattr(sys, attr, \"NOTFOUND\")}')\n except:\n  print(f'{attr}: ERROR')"),
    
    # Test format string
    ("format", "d = {'key': 'value'}\nprint('{d[key]}'.format(d=d))"),
    
    # Test memoryview
    ("memview", "mv = memoryview(b'test')\nprint(mv[0])"),
]

for label, code in tests:
    if not code.strip(): continue
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=15)
        body = r.json()
        po = body.get("print_output", "")
        err = body.get("error", "")
        kind = body.get("kind", "")
        print(f"=== {label} ===")
        if po and po.strip():
            for line in po.strip().split('\n'):
                print(f"  {line}")
        if err: print(f"  ERR: {err[:200]}")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(1.5)

client.close()
