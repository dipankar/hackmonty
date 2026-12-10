import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # list.sort with key - does it work?
    ("list_sort", """nogc = []
data = [0, 1, 2, 3, 4]
def key_fn(x):
    global nogc
    if x == 3:
        for i in range(2000):
            nogc.append([5, 5, 5])
    print(f'key({x}): data={data}')
    return x
data.sort(key=key_fn)
print(f'result: {data}')"""),

    # filter with function that prints - does the order change?
    ("filter_order", """nogc = []
data = [0, 1, 2, 3]
def fn(x):
    if x == 0:
        for i in range(2000):
            nogc.append([5, 5, 5])
    print(f'fn({x})')
    return x % 2 == 0
r = list(filter(fn, data))
print(f'result: {r}')
print(f'data unchanged: {data}')"""),

    # Try filter with NOT returning True to see if filter skips
    ("filter_skip", """def is_odd(x):
    print(f'is_odd({x})')
    return x % 2 == 1
r = list(filter(is_odd, [1, 2, 3, 4, 5]))
print(f'result: {r}')"""),

    # Try map with function
    ("map_fn", """def double(x):
    return x * 2
r = list(map(double, [1, 2, 3]))
print(f'result: {r}')"""),

    # min with key?
    ("min_key", """def neg(x):
    return -x
try:
    r = min([1, 2, 3], key=neg)
    print(f'min: {r}')
except Exception as e:
    print(f'error: {type(e).__name__}: {str(e)[:200]}')"""),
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
