import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # re module - what's available?
    ("re_attrs", """import re
for attr in dir(re):
    print(attr)"""),
    
    # re.findall
    ("re_findall", """import re
r = re.findall(r'\\d+', 'abc123def456')
print(r)"""),
    
    # re.search
    ("re_search", """import re
m = re.search(r'(\\d+)', 'abc123')
if m:
    print(m.group(0))
    print(m.group(1))"""),

    # re.match
    ("re_match", """import re
m = re.match(r'(\\w+)@(\\w+)', 'user@host')
if m:
    print(m.group(1))
    print(m.group(2))"""),
    
    # re.split
    ("re_split", """import re
r = re.split(r'\\s+', 'a b  c   d')
print(r)"""),
    
    # re.escape
    ("re_escape", """import re
r = re.escape('test.123')
print(r)"""),
    
    # re.compile
    ("re_compile", """import re
p = re.compile(r'\\d+')
r = p.findall('abc123def456')
print(r)"""),

    # Can we use re to read files? Unlikely but let's check
    ("re_file", """import re
try:
    with open('/data/sample.txt') as f:
        data = f.read()
        r = re.findall(r'.+', data)
        print(r)
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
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
