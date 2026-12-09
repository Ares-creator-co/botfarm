import json
import sys
import time

import requests

uuid = sys.argv[1]
url = f"http://localhost:8000/api/stream/{uuid}"
print("streaming:", url)
start = time.time()
frames = 0
with requests.get(url, stream=True, timeout=(10, 60)) as r:
    for line in r.iter_lines(decode_unicode=True):
        if time.time() - start > 20:
            break
        if line and line.startswith("data: "):
            d = json.loads(line[6:])
            frames += 1
            print(f"{time.time()-start:6.1f}s frame #{frames} state={d['state']} "
                  f"b64len={len(d['b64'] or '')} url={d['url'][:60]}")
print("total frames in 20s:", frames)
