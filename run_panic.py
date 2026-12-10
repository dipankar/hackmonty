import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # ReDoS - catastrophic backtracking
    ("redos", """import re
try:
    r = re.compile(r'(a|aa)+b')
    result = r.match('a' * 100)
    print(f'ok: {result}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Extreme datetime
    ("extreme_date", """from datetime import datetime
try:
    d = datetime(9999, 12, 31)
    print(d)
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Negative year
    ("neg_date", """from datetime import datetime
try:
    d = datetime(-1, 1, 1)
    print(d)
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Nested list JSON serialization - might overflow
    ("nested_json", """import json
a = []
for i in range(1000):
    a = [a]
try:
    json.dumps(a)
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),

    # Try to cause arithmetic overflow
    ("overflow", """x = 2**62
print(x)
y = x * x  # 2**124
print(y)
z = x * x * x * x  # 2**248
print(z)"""),
    
    # Division by zero in unusual context
    ("div_zero", """try:
    x = 1 // 0
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Recursion in JSON dumps
    ("json_recursion", """import json
a = []
a.append(a)
try:
    json.dumps(a)
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Huge string multiplication
    ("huge_str", """try:
    s = 'x' * 10000000
    print(f'len: {len(s)}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
]

for label, code in tests:
    if not code.strip(): continue
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=30)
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
            print(f"  *** INTERESTING! ***")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(2)

client.close()
