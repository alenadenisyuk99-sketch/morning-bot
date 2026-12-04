import urllib.request, json, os
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
for chat_id in [-1002879305150, -1003988330017]:
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/getChat?chat_id={chat_id}", timeout=15) as r:
            c = json.loads(r.read())["result"]
        print(chat_id, "|", c.get("title"), "|", c.get("type"))
    except Exception as e:
        print(chat_id, "| error:", e)
