import httpx, json, time
client = httpx.Client(timeout=15)

tests = [
    # os.open
    ("os.open", "import os\nprint(hasattr(os, 'open'))"),
    
    # os.fdopen  
    ("os.fdopen", "import os\nprint(hasattr(os, 'fdopen'))"),
    
    # os.read
    ("os.read", "import os\nprint(hasattr(os, 'read'))"),
    
    # os.write
    ("os.write", "import os\nprint(hasattr(os, 'write'))"),
    
    # os.dup
    ("os.dup", "import os\nprint(hasattr(os, 'dup'))"),
    
    # Try open() with fd number
    ("open fd 3", "try:\n print(open(3, 'rb'))\nexcept Exception as e:\n print(type(e).__name__)"),
    
    # enumerate on dict
    ("enumerate", "d = {'a':1,'b':2}\nfor k,v in enumerate(d):\n print(k,v)"),
    
    # zip
    ("zip", "for a,b in zip([1,2],[3,4]):\n print(a,b)"),
    
    # reversed
    ("reversed", "for x in reversed([1,2,3]):\n print(x)"),
    
    # map with None (identity)
    ("map_none", "r = list(map(None, [1,2,3]))\nprint(r)"),
    
    # any/all short-circuit
    ("any/all", "print(any([False, True, False]))\nprint(all([True, True, False]))"),
    
    # sum with start
    ("sum", "print(sum([1,2,3]))\nprint(sum([1,2,3], 10))"),
    
    # pow
    ("pow", "print(pow(2, 10))\nprint(pow(2, 10, 7))"),
    
    # slice object
    ("slice", "s = slice(1, 5, 2)\nprint(type(s))\nprint(s)"),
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
