import concurrent.futures
import json
import subprocess
import threading
import time

import requests

bots = requests.get("http://localhost:8000/api/bots", timeout=30).json()
uuids = [b["uuid"] for b in bots][:8]
print("bots:", len(bots))


def sample_cpu():
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-Process | Where-Object {$_.Name -like '*python*'} | "
         "Measure-Object CPU -Sum).Sum"],
        capture_output=True, text=True).stdout.strip()
    return float(out or 0)


results = {}


def consume(uuid):
    frames = 0
    last_len = None
    try:
        with requests.get(f"http://localhost:8000/api/stream/{uuid}", stream=True,
                          timeout=(10, 60)) as r:
            t0 = time.time()
            for line in r.iter_lines(decode_unicode=True):
                if time.time() - t0 > 15:
                    break
                if line and line.startswith("data: "):
                    d = json.loads(line[6:])
                    if d.get("b64"):
                        frames += 1
                        last_len = len(d["b64"])
        return (uuid[:8], frames, last_len, d.get("state") if frames else "none")
    except Exception as e:
        return (uuid[:8], -1, 0, str(e)[:50])


cpu0 = sample_cpu()
t0 = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    for res in ex.map(consume, uuids):
        print("bot %s: frames=%s lastlen=%s state=%s" % res)
cpu1 = sample_cpu()
print(f"wall: {time.time()-t0:.1f}s, python CPU delta: {cpu1-cpu0:.2f}s over 15s wall")
