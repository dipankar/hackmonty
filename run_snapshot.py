import httpx, json, time
client = httpx.Client(timeout=30)

# First, trigger a name_lookup_snapshot for 'bytearray'
code = "print(bytearray(b'test'))"

r = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code}, timeout=15)
body = r.json()
print(f"Initial response:")
print(f"  kind: {body.get('kind')}")
print(f"  id: {body.get('id')}")
print(f"  snapshot_id: {body.get('snapshot_id')}")
print(f"  name: {body.get('name')}")
print(f"  print_output: {body.get('print_output', '')}")
print(f"  body keys: {list(body.keys())}")
print(json.dumps(body, indent=2)[:1000])

if body.get('kind') == 'name_lookup_snapshot':
    snapshot_id = body.get('id')
    name = body.get('name')
    print(f"\nName lookup for: {name}")
    
    # Now try to resume with open function
    # First, what's possible?
    resume = {"kind": "name_lookup", "value": "test_value"}
    r2 = client.post(f"https://hackmonty.com/run/{snapshot_id}/",
        headers={"content-type": "application/json"},
        json=resume, timeout=15)
    body2 = r2.json()
    print(f"\nResume with string:")
    print(f"  kind: {body2.get('kind')}")
    print(f"  print: {body2.get('print_output', '')}")
    print(f"  output: {body2.get('output')}")
    print(f"  body: {json.dumps(body2, indent=2)[:1000]}")

client.close()
