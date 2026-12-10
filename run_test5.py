import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # Dict methods available
    ("dict methods", """d = {'a': 1}
for attr in ['keys','values','items','get','pop','update','clear','copy','setdefault','__getitem__','__setitem__']:
    print(f'{attr}: {hasattr(d, attr)}')"""),

    # What happens if we modify os.environ
    ("environ_mod", """import os
os.environ['SECRET'] = 'test'
print(os.environ['SECRET'])
print(os.environ.get('SECRET', 'NONE'))"""),
    
    # Try to use environ as dict with more methods
    ("environ_list", """import os
print(type(os.environ))
for attr in ['keys','values','items','get','pop','update','copy','clear','setdefault']:
    print(f'{attr}: {hasattr(os.environ, attr)}')"""),

    # Generator expression materialization test
    ("genexpr_detail", """def test():
    g = (x for x in [1, 2, 3])
    print(f'type: {type(g)}')
    print(f'value: {g}')
    if hasattr(g, '__iter__'):
        for item in g:
            print(f'item: {item}')
test()"""),

    # Set types
    ("set types", """s = {1, 2, 3}
print(type(s))
for attr in ['add','remove','discard','pop','clear','copy','update','intersection','union']:
    print(f'{attr}: {hasattr(s, attr)}')"""),

    # frozenset
    ("frozenset", """fs = frozenset([1, 2, 3])
print(type(fs))
print(fs)"""),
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
