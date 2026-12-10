import httpx, json, time
client = httpx.Client(timeout=30)

# Test what triggers name_lookup_snapshot vs function_snapshot
tests = [
    ("print(vars)", "print(vars)"),
    ("print(dir)", "print(dir)"),
    ("dir([])", "dir([])"),
    ("vars()", "vars()"),
]

for label, code in tests:
    r = client.post("https://hackmonty.com/run/",
        headers={"content-type": "application/json"},
        json={"code": code}, timeout=15)
    body = r.json()
    kind = body.get("kind", "")
    print(f"=== {label} ===")
    print(f"  kind: {kind}")
    if kind == "name_lookup_snapshot":
        print(f"  name: {body.get('name')}")
        print(f"  id: {body.get('id')}")
        # Try to resolve with None
        sid = body.get('id')
        resume = {"kind": "name_lookup", "value": None}
        r2 = client.post(f"https://hackmonty.com/run/{sid}/",
            headers={"content-type": "application/json"},
            json=resume, timeout=15)
        body2 = r2.json()
        print(f"  resume kind: {body2.get('kind')}")
        print(f"  print: {body2.get('print_output', '')[:200]}")
        print(f"  output: {body2.get('output')}")
    elif kind == "function_snapshot":
        print(f"  fn: {body.get('function_name')}")
        print(f"  id: {body.get('snapshot_id')}")
    print()
    time.sleep(2)

client.close()
