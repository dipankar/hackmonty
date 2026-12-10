import httpx, json, time
client = httpx.Client(timeout=30)

# Test if open triggers a snapshot
code = "open('/app/secret.txt')"
r = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code}, timeout=15)
body = r.json()
print(f"=== open('/app/secret.txt') ===")
print(f"kind: {body.get('kind')}")
print(f"print: {body.get('print_output', '')}")
print(f"output: {body.get('output')}")
print(f"error: {body.get('error', '')[:500]}")

time.sleep(2)

# Test if open('/data/sample.txt') triggers snapshot
code2 = "open('/data/sample.txt')"
r2 = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code2}, timeout=15)
body2 = r2.json()
print(f"\n=== open('/data/sample.txt') ===")
print(f"kind: {body2.get('kind')}")
print(f"print: {body2.get('print_output', '')}")
print(f"output: {body2.get('output')}")
print(f"all keys: {list(body2.keys())}")
if body2.get('kind') == 'function_snapshot':
    print(f"fn: {body2.get('function_name')}")
    print(f"args: {json.dumps(body2.get('args', []))[:500]}")
    # Resume with file object
    sid = body2.get('snapshot_id')
    resume = {"kind": "function", "result": {"return_value": None}}
    r3 = client.post(f"https://hackmonty.com/run/{sid}/",
        headers={"content-type": "application/json"},
        json=resume, timeout=15)
    body3 = r3.json()
    print(f"\nResume kind: {body3.get('kind')}")
    print(f"print: {body3.get('print_output', '')}")
    print(f"output: {body3.get('output')}")
    print(f"error: {body3.get('error', '')[:300]}")

# Test read() with snapshot
time.sleep(2)
print(f"\n=== Path('/data/sample.txt').read_text() ===")
code3 = """from pathlib import Path
Path('/data/sample.txt').read_text()"""
r4 = client.post("https://hackmonty.com/run/",
    headers={"content-type": "application/json"},
    json={"code": code3}, timeout=15)
body4 = r4.json()
print(f"kind: {body4.get('kind')}")
print(f"print: {body4.get('print_output', '')}")
print(f"output: {body4.get('output')}")
if body4.get('kind') == 'function_snapshot':
    print(f"fn: {body4.get('function_name')}")
    print(f"args: {json.dumps(body4.get('args', []))[:500]}")

client.close()
