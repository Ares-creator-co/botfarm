import requests, pathlib
base = "https://huggingface.co/datasets/alujjdnd/Reddit-US-UK/resolve/main/compressed-raw/{}_comments.zst"
out = pathlib.Path(r"C:\botfarm\training\raw")
for sub, size in [("sheffield", 13454544), ("newcastle", 20660451), ("manchester", 59462802)]:
    p = out / f"{sub}_comments.zst"
    if p.exists() and p.stat().st_size == size:
        print(sub, "cached"); continue
    print(sub, "downloading...")
    r = requests.get(base.format(sub), timeout=600, stream=True)
    r.raise_for_status()
    with open(p, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    print(sub, p.stat().st_size)
