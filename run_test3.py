import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # What counts as an allocation?
    ("empty list", "x = []\nprint('empty list ok')"),
    ("list with 10 items", "x = [1,2,3,4,5,6,7,8,9,10]\nprint('list with 10 items ok')"),
    ("list of empty lists", "x = [[],[],[],[]]\nprint('list of 4 empty lists ok')"),
    
    # Large list expansion
    ("list expand", """x = []
for i in range(10):
    x.append(i)
print(f'{len(x)} items')"""),

    # dict with items
    ("dict items", """d = {}
for i in range(10):
    d[i] = i
print(f'{len(d)} items')"""),

    # bytes
    ("bytes empty", "b = b''\nprint('empty bytes ok')"),
    ("bytes 10", "b = b'abcdefghij'\nprint('10 byte bytes ok')"),
    
    # Can we allocate 5000 items in a single list?
    ("5000 items 1 list", """x = []
for i in range(5000):
    x.append(i)
print(f'{len(x)} items in 1 list ok')"""),

    # What about 5 items each in 1000 lists?
    ("1000 lists 5 items", """x = []
for i in range(1000):
    x.append([i]*5)
print(f'{len(x)} lists ok')"""),
]

for label, code in tests:
    if not code.strip(): continue
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=30)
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
