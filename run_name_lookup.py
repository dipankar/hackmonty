import httpx, json, time
client = httpx.Client(timeout=30)

# Properly test name_lookup_snapshot resume
code = "print(vars)"

r = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code}, timeout=15)
body = r.json()
print(f"=== Name lookup details ===")
print(f"All keys: {list(body.keys())}")
for k, v in body.items():
    print(f"  {k}: {json.dumps(v)[:200]}")

snapshot_id = body.get("snapshot_id") or body.get("id")
name = body.get("name")

if snapshot_id and name:
    print(f"\n=== Resuming with open function ===")
    
    # Try to inject open as the value
    resume = {"kind": "name_lookup", "value": open}
    r2 = client.post(f"https://hackmonty.com/run/{snapshot_id}/",
        headers={"content-type": "application/json"},
        json=resume, timeout=15)
    body2 = r2.json()
    print(f"resume kind: {body2.get('kind')}")
    print(f"print: {body2.get('print_output', '')}")
    
    # If it continues, try more
    if body2.get('kind') == 'completed':
        print(f"output: {body2.get('output')}")
    elif body2.get('kind') != 'runtime_error':
        print(f"next kind: {body2.get('kind')}")
        # Try to read a file via the injected open
        snapshot_id2 = body2.get("snapshot_id") or body2.get("id")
        name2 = body2.get("name")
        if name2 == "open":
            print(f"  Next name lookup: {name2}")
        elif body2.get('kind') == 'function_snapshot':
            fn_name = body2.get('function_name')
            print(f"  Function snapshot: {fn_name}")

client.close()
