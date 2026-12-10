import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # asyncio open?
    ("asyncio_open", """import asyncio
try:
    print(asyncio.open)
except AttributeError as e:
    print(f'no open: {e}')"""),

    # asyncio details
    ("asyncio_details", """import asyncio
print(type(asyncio))
for attr in dir(asyncio):
    print(f'  {attr}')"""),
    
    # Try subprocess in asyncio
    ("asyncio_subprocess", """import asyncio
print(hasattr(asyncio, 'create_subprocess_exec'))
print(hasattr(asyncio, 'create_subprocess_shell'))
print(hasattr(asyncio, 'open_connection'))
print(hasattr(asyncio, 'start_server'))"""),

    # asyncio.sleep
    ("asyncio_sleep", """import asyncio
async def test():
    await asyncio.sleep(0.1)
    return 42
r = asyncio.run(test())
print(r)"""),
    
    # Can we construct URL from available components?
    ("url_parts", """# Check if urllib or urllib.parse exist
try:
    import urllib
    print(urllib)
except: print('no urllib')
try:
    import urllib.parse
    print(urllib.parse)
except: print('no urllib.parse')"""),

    # Try using the 'os' module to get more than just getenv
    ("os_inside", """import os
# What attributes does os actually have?
for attr in dir(os):
    print(attr)"""),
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
