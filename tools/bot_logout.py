import json, os, urllib.request
t = os.environ["BOT_TOKEN"].strip()
base = f"https://api.telegram.org/bot{t}"
for m in ("deleteWebhook", "logOut", "close"):
    try:
        with urllib.request.urlopen(f"{base}/{m}") as r:
            d = json.load(r)
        print(m, d.get("ok"), d.get("description", ""))
    except Exception as e:
        print(m, "err", e)