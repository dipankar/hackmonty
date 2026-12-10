import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Test: Can we get the sort to use a different list via global mutation?
    ("sort_global_mutate", """data = [1, 2, 3, 4, 5]
nogc = []
def sort_key(x):
    global data, nogc
    if x == 2:
        # Free the original list by replacing global ref
        del data[:]  # This works on list but items are already moved
        for i in range(2000):
            nogc.append([])
        print(f'nogc: {len(nogc)}')
    return x

try:
    data.sort(key=sort_key)
    print(f'result: {data}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),

    # Test: What if we PASS the list to the builtin and it gets removed from stack?
    ("filter_global", """data = [1, 2, 3]
nogc = []
def filter_fn(x):
    global data, nogc
    if x == 1:
        data = None
        for i in range(2000):
            nogc.append([i, i, i])
        print(f'allocated {len(nogc)} items')
    return True
result = list(filter(filter_fn, data))
print(f'result: {result}')
print(f'data: {data}')"""),

    # Test: Can we allocate many small items to exhaust a heap page?
    ("heap_exhaust", """nogc = []
for i in range(256):
    nogc.append(i)
print(f'256 ints ok')

# Each int might need a heap slot
nogc2 = []
for i in range(256):
    nogc2.append([])
print(f'256 lists ok')"""),

    # Test: Do strings count as allocations?
    ("string_allocs", """nogc = []
for i in range(5000):
    nogc.append(f'x{i}')
print(f'{len(nogc)} strings created')"""),

    # Test: Can we use a Python function to get code object?
    ("fn_code", """def f():
    return 42
print(type(f))
try:
    print(f.__code__)
except:
    print('no __code__')
try:
    print(dir(f))
except:
    print('no dir on fn')"""),

    # What about using __iter__ on a list during sort?
    ("iter_in_sort", """data = [1, 2, 3]
def key_iter(x):
    if x == 2:
        it = iter(data)
        try:
            print(f'next: {next(it)}')
        except Exception as e:
            print(f'next error: {type(e).__name__}')
    return x
data.sort(key=key_iter)"""),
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
