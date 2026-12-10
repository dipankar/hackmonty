import httpx, json, time
client = httpx.Client(timeout=15)

def try_read(path):
    code = f"""from pathlib import Path
try:
 p = Path('{path}')
 data = p.read_bytes()
 print(f'len={{len(data)}}')
 print(f'hex={{data.hex()}}')
 try:
  text = data.decode('utf-8')
  print(f'utf8: {{text}}')
 except:
  print(f'not valid utf8')
  for enc in ['latin-1','cp1252','iso8859-1']:
   try:
    print(f'{{enc}}: {{data.decode(enc)[:500]}}')
   except:
    pass
except Exception as e:
 print(type(e).__name__,':',str(e)[:200])"""
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=10)
        body = r.json()
        po = body.get("print_output", "").strip()
        err = body.get("error", "")
        return po, err
    except Exception as e:
        return "", str(e)

paths = [
    '/data/assets/data.bin',
    '/data/assets/legacy-latin1.txt',
    '/data/assets/favicon.ico',
]

for p in paths:
    po, err = try_read(p)
    print(f"=== {p} ===")
    if po:
        for line in po.split('\n'):
            print(f"  {line}")
    if err:
        print(f"  ERR: {err[:200]}")
    time.sleep(2)

client.close()
