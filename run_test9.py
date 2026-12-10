import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Test sort with very high allocation count
    ("sort_large", """nogc = []
data = list(range(100))
def sort_big(x):
    global nogc
    if x == 99:
        for i in range(4500):
            nogc.append([i, i, i])
        print(f'allocated {len(nogc)} items')
    return x
data.sort(key=sort_big)
print(f'sort ok, data len={len(data)}')"""),

    # Test sort in sort - nested sorts
    ("nested_sort", """nogc = []
inner = [10, 20, 30]
def outer_key(x):
    global nogc
    if x == 3:
        inner.sort(reverse=True)
        for i in range(1500):
            nogc.append([i])
    return x
data = [1, 2, 3, 4, 5]
data.sort(key=outer_key)
print(f'data: {data}')
print(f'inner: {inner}')"""),

    # Test what happens if we ALLOCATE a lot in sort key but also free
    ("alloc_free", """nogc = []
survivors = []
data = list(range(100))
def alloc_fn(x):
    global nogc
    if x == 50:
        nogc = []
        for i in range(2000):
            survivors.append([i])
        print(f'survivors: {len(survivors)}')
    return x
data.sort(key=alloc_fn)
print(f'done')"""),

    # Does the sort copy items to a new list before sorting?
    ("sort_deep_copy", """original = [1, 2, 3]
def key_check(x):
    print(f'  key({x}): original = {original}')
    return x
original.sort(key=key_check)
print(f'original: {original}')"""),

    # What type is the key function? Can we introspect it?
    ("key_type", """def fn(x): return x
print(type(fn))
print(dir(fn))"""),

    # Can we attach attributes to functions?
    ("fn_attrs", """def fn(x): return x
try:
    fn.attr = 'test'
    print(fn.attr)
except:
    print('can.t set attr on fn')"""),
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
