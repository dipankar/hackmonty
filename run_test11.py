import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Max allocation in sort key
    ("sort_maxalloc", """nogc = []
data = list(range(100))
def sort_max(x):
    global nogc
    if x == 99:
        print('allocating max...')
        try:
            for i in range(4800):
                nogc.append([i, i, i])
            print(f'done: {len(nogc)}')
        except MemoryError as e:
            print(f'mem err: {str(e)[:100]}')
    return x
data.sort(key=sort_max)
print(f'sort complete, data={data[:5]}')"""),

    # Try with nearly 5000 allocs split across multiple key calls
    ("sort_multi_alloc", """nogc = []
data = list(range(20))
counter = [0]
def sort_multi(x):
    global nogc
    counter[0] += 1
    if counter[0] % 5 == 0:
        for i in range(250):
            nogc.append([i])
    return x
data.sort(key=sort_multi)
print(f'done, nogc={len(nogc)}')"""),

    # object.__getattribute__ exists?
    ("object_ga", "try:\n print(object.__getattribute__)\nexcept: print('no')"),
    
    # type.__getattribute__ with string arg
    ("type_getattr_str", "print(type.__getattribute__(type(1), '__name__'))"),
    
    # Use str method - capitalize, etc.
    ("str_methods", "print('hello'.upper())\nprint('hello'.replace('l', 'x'))"),
    
    # Try list methods
    ("list_methods", """x = [1,2,3]
print(x.count(1))
print(x.index(2))
x.insert(0, 0)
print(x)
x.remove(3)
print(x)"""),
    
    # Can we use sorted() without key?
    ("sorted_nokey", """r = sorted([3,1,2])
print(r)
r2 = sorted([3,1,2], reverse=True)
print(r2)"""),
    
    # Can we compress memory usage?
    ("compress", """# Create items then free some
a = []
for i in range(100):
    a.append([])
print(f'len={len(a)}')
a.clear()
print(f'cleared={len(a)}')
# Try to re-use the freed heap slots
for i in range(100):
    a.append([i])
print(f'refilled={len(a)}')"""),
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
