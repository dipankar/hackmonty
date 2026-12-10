import httpx, json, time
client = httpx.Client(timeout=30)

# Try to inject strings that might be evaluated
code = "import sys; sys.stdout.write('test')"

r = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code}, timeout=15)
body = r.json()
print(f"=== Test 1 ===")
print(f"kind: {body.get('kind')}")
print(f"output: {body.get('output')}")
print(f"print: {body.get('print_output', '')}")
print(f"error: {body.get('error', '')}")

time.sleep(2)

# Try memoryview which triggers snapshot
code2 = "memoryview(b'test')"
r2 = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code2}, timeout=15)
body2 = r2.json()
print(f"\n=== memoryview ===")
print(f"kind: {body2.get('kind')}")
if body2.get('kind') == 'function_snapshot':
    sid = body2.get('snapshot_id')
    fn = body2.get('function_name')
    args = body2.get('args', [])
    print(f"fn: {fn}")
    print(f"args: {json.dumps(args)[:300]}")
    
    # Resume with a return value
    resume = {"kind": "function", "result": {"return_value": None}}
    r3 = client.post(f"https://hackmonty.com/run/{sid}/",
        headers={"content-type": "application/json"},
        json=resume, timeout=15)
    body3 = r3.json()
    print(f"\nResume kind: {body3.get('kind')}")
    print(f"print: {body3.get('print_output', '')}")
    print(f"output: {body3.get('output')}")
    if body3.get('kind') == 'function_snapshot':
        print(f"next fn: {body3.get('function_name')}")

client.close()
