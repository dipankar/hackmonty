import httpx, json, time
client = httpx.Client(timeout=30)

tests = [
    # Test object.__getattribute__ via name lookup exploit
    ("object_ga_detail", """import sys
try:
    obj = object
    # Try to access __getattribute__
    print(dir(object))
except Exception as e:
    print(f'error: {type(e).__name__}: {str(e)[:200]}')"""),

    # Can we use type() to get type of functions?
    ("type_of_fn", """print(type(print))
print(type(len))
print(type(max))
print(type(sorted))"""),

    # sorted() without key - does it work on empty?
    ("sorted_empty", "print(sorted([]))"),
    
    # Does sorted() work with reverse?
    ("sorted_reverse", "print(sorted([3,1,2], reverse=True))"),
    
    # Generator materialization exploit
    ("gen_materialize", """# If genexprs are lists, can we exploit iterator confusion?
data = [1, 2, 3]
g = (x for x in data)

# Test 1: in operator (should iterate)
print(1 in g)
print(f'After in: {g}')

# Test 2: Can we call list methods on it?
print(type(g))
# If it's a list, can we index it?
print(g[0])"""),

    # Can we use a generator as sort key?
    ("gen_sort_key", """def make_key():
    return (x for x in [1, 2, 3])

data = [5, 1, 3]
try:
    data.sort(key=make_key())
    print(f'sorted: {data}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Can generator expression reference itself?
    ("self_ref", """x = [1, 2, 3]
# This should be a list
g = (i for i in x)
# If g is a list[1,2,3], what about mutation?
print(type(g))
g.append(4)  # If it's a list
print(g)"""),

    # Try mapping id on a list
    ("id_list", """vals = [[1], [2], [3]]
ids = [id(v) for v in vals]
print(ids)
# Can we find pattern?
for i in range(len(ids)-1):
    diff = ids[i+1] - ids[i]
    print(f'  diff[{i}] = {diff}')"""),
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
