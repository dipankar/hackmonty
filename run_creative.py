import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # % format string - can we access attributes?
    ("pct_format", """class Fake:
    secret = 'test_value'
    def __str__(self):
        return 'fake'
try:
    print('%(secret)s' % Fake())
except Exception as e:
    print(f'pct format error: {type(e).__name__}: {e}')"""),

    # Try % format with dict
    ("pct_dict", """d = {'key': 'value'}
print('%(key)s' % d)
print('%s' % d)"""),
    
    # Try % format with tuple
    ("pct_tuple", """t = (1, 2, 3)
print('%s %s %s' % t)"""),
    
    # Can we use % format to access tuple items?
    ("pct_index", """try:
    print('%(0)s' % ('a', 'b'))
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Coroutine send
    ("coro_send", """async def f():
    x = await sleep(0)
    return x
c = f()
print(type(c))
print(dir(c))"""),
    
    # asyncio run
    ("asyncio_run", """import asyncio
async def test():
    return 42
try:
    r = asyncio.run(test())
    print(f'result: {r}')
except Exception as e:
    print(f'error: {type(e).__name__}: {e}')"""),
    
    # Generator materialization scope - can we capture builtins?
    ("genexpr_scope", """x = 42
# Genexpr should capture x's value at creation time
# In Monty it's materialized immediately
r = (x for y in [1])
print(f'r = {r}')
# Try to access the original generator object... 
# but it's a list now
print(f'type = {type(r)}')
# This is interesting - if genexprs are lists, maybe we can exploit
# the difference in when the iterable is evaluated? 
data = [1, 2, 3]
g = (z for z in data)
data.append(4)
print(f'g = {g}')
# In CPython, g would include 4
# In Monty..."""),

    # What about double genexpr?
    ("double_gen", """data = [1, 2, 3]
g = (x*2 for x in (y+1 for y in data))
print(f'double gen: {g}')
print(f'type: {type(g)}')"""),
]

for label, code in tests:
    if not code.strip(): continue
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=15)
        body = r.json()
        po = body.get("print_output", "").strip()
        err = body.get("error", "")
        kind = body.get("kind", "")
        print(f"=== {label} ===")
        if po:
            for line in po.split('\n'):
                print(f"  {line}")
        if err: print(f"  ERR: {err[:300]}")
        if kind not in ("completed", "runtime_error"):
            print(f"  KIND: {kind}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(2)

client.close()
