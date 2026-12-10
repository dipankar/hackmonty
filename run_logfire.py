import httpx, json, time
client = httpx.Client(timeout=30)

# The Logfire traces might reveal how code runs, including env vars
# But first, let's try more creative sandbox escapes

tests = [
    # Can we read from Logfire URL?
    ("logfire_fetch", """import httpx as hx
try:
    print(hx)
except: print('no httpx')"""),
    
    # Check if socket module exists
    ("socket", """try:
    import socket
    print('socket:', socket)
except: print('no socket')"""),

    # Check for requests module
    ("requests", """try:
    import requests
    print('requests:', requests)
except: print('no requests')"""),

    # Try subprocess
    ("subprocess_check", """try:
    import subprocess
    print('subprocess:', subprocess)
except: print('no subprocess')"""),

    # Check if we can access command line args
    ("argv", """import sys
try:
    print(sys.argv)
except: print('no argv')"""),

    # Is there a way to get the server's IP/internal info?
    ("server_info", """import os
# Try os.uname for server info
try:
    print(os.uname())
except: pass
# Try os.getuid
try:
    print(os.getuid())
except: pass"""),

    # Deep recursion to crash VM and leak info
    ("crash_leak", """def crash():
    [crash() for x in [1]]
crash()"""),

    # try exec/eval/compile from inside name_lookup
    ("inject_builtins", """# If we need __builtins__ - generate it
names = ['eval', 'exec', 'open', '__import__', 'compile']
builtins = {}
for n in names:
    try:
        builtins[n] = eval(f'__builtins__[n]')
    except:
        pass
print(builtins)"""),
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
