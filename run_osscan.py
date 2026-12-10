import httpx, json, time
client = httpx.Client(timeout=15)

# Each test is one os function
os_functions = [
    'os.name', 'os.sep', 'os.extsep', 'os.linesep',
    'os.getcwd', 'os.chdir', 'os.listdir',
    'os.mkdir', 'os.makedirs', 'os.rmdir',
    'os.remove', 'os.unlink', 'os.rename',
    'os.stat', 'os.lstat', 'os.chmod',
    'os.symlink', 'os.readlink', 'os.link',
    'os.access', 'os.pathsep', 'os.curdir',
    'os.pardir', 'os.W_OK', 'os.R_OK', 'os.X_OK',
    'os.environ', 'os.getenv', 'os.putenv',
    'os.system', 'os.popen', 'os.execv',
    'os.fork', 'os.kill', 'os.getpid',
    'os.getuid', 'os.getgid', 'os.geteuid',
    'os.getegid', 'os.times', 'os.uname',
]

results = []
for fn in os_functions:
    code = f"import os\nprint(hasattr(os, '{fn.split('.')[-1]}'))"
    try:
        r = client.post("https://hackmonty.com/run/",
            headers={"content-type": "application/json"},
            json={"code": code}, timeout=10)
        body = r.json()
        po = body.get("print_output", "").strip()
        available = po == "True"
        results.append((fn, available, body.get("error", "")))
    except Exception as e:
        results.append((fn, False, str(e)))
    time.sleep(1)

print("Available os functions:")
for fn, avail, err in results:
    if avail:
        print(f"  {fn}")
print()
print("Not available:")
for fn, avail, err in results:
    if not avail:
        print(f"  {fn}: {err[:80]}")

client.close()
