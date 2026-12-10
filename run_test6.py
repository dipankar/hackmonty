import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Test: Can we use os.environ as dict to get methods from dict?
    ("environ methods", """import os
d = {}
print(type(os.environ) is type(d))
print(type(os.environ) == type(d))"""),
    
    # Try to read os.environ via __getitem__ directly
    ("environ getitem", """import os
try:
    print(os.environ.__getitem__('SECRET'))
except:
    pass
try:
    for k in os.environ:
        print(f'k={k}, v={os.environ[k]}')
except Exception as e:
    print(type(e).__name__, e)"""),
    
    # Can we use list comprehension with os.environ
    ("environ comp", """import os
r = [k for k in os.environ]
print(r)"""),
    
    # Try to set environ then read it
    ("environ set then get", """import os
os.environ['MY_KEY'] = 'my_value'
print(os.environ['MY_KEY'])"""),
    
    # Generator expression within sort
    ("genexpr sort", """data = [5, 3, 1, 4, 2]
# Use generator expression that's eagerly evaluated
g = (x*2 for x in data)
print(f'g = {g}')
print(f'type = {type(g)}')"""),

    # Can we access the "already-evaluated" generator as list?
    ("genexpr as list", """x = [1,2,3]
r = (item for item in x)
# If it's materialized, len might work
print(len(r))
print(r[0])"""),

    # What about list comprehension?
    ("list comp", """r = [x*2 for x in [1,2,3]]
print(r)
print(type(r))"""),
    
    # Dict comprehension
    ("dict comp", """r = {x: x*2 for x in [1,2,3]}
print(r)
print(type(r))"""),
    
    # Try in keyword on generator expression (if materialized to list)
    ("genexpr in", """r = (x for x in [1,2,3])
print(1 in r)
print(4 in r)"""),
    
    # Can we call next() on generator expression?
    ("genexpr next", """g = (x for x in [1,2,3])
try:
    print(next(g))
except Exception as e:
    print(type(e).__name__, ': ', e)"""),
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
