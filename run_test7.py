import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Veria PoC with HM2 limits - filter()
    ("filter_veria", """nogc = []
def trigger(item):
    if item == 0:
        for i in range(2000):
            nogc.append([5, 5, 5])
    print(item)
    return True
list(filter(trigger, [0, 1]))"""),

    # filter with print_order that shows corruption
    ("filter_corrupt_test", """nogc = []
def trigger2(item):
    print(f'  got: {item}')
    if item == 0:
        print('  allocating...')
        for i in range(2000):
            nogc.append([5, 5, 5])
        print('  done allocating')
    return True
result = list(filter(trigger2, [0, 1, 2, 3]))
print(f'result: {result}')"""),

    # sorted() Veria style
    ("sorted_veria", """nogc = []
def sort_key(item):
    if item == 1:
        for i in range(2000):
            nogc.append([5, 5, 5])
    print(sorted_data)
    return item
sorted_data = [0, 1, 2, 3]
try:
    result = sorted(sorted_data, key=sort_key)
    print(f'result: {result}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),

    # max() with key
    ("max_veria", """nogc = []
def max_key(x):
    if x == 2:
        for i in range(2000):
            nogc.append([5, 5, 5])
    print(data)
    return 0
data = [1, 2, 3, 4]
result = max(data, key=max_key)
print(f'max: {result}')
print(f'data: {data}')"""),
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
