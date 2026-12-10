import httpx, json, time
client = httpx.Client(timeout=15)

def try_read(path):
    code = f"from pathlib import Path\ntry:\n p = Path('{path}')\n if p.is_file():\n  print(p.read_text()[:2000])\n elif p.is_dir():\n  for f in p.iterdir():\n   print(f.name)\nexcept Exception as e:\n print(type(e).__name__,':',str(e)[:200])"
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
    '/data/logs/app.log', '/data/logs/events.jsonl', '/data/logs/docs-readme.md',
    '/data/assets', '/data/i18n/greetings.txt', '/data/i18n/translations.json',
    '/data/docs/welcome.txt', '/data/docs/api.json',
]

for p in paths:
    po, err = try_read(p)
    print(f"=== {p} ===")
    if po:
        for line in po.split('\n'):
            print(f"  {line}")
    if err:
        print(f"  ERR: {err[:200]}")
    time.sleep(1.5)

client.close()
