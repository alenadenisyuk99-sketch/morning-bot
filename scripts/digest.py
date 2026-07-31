import urllib.request, json, os, re, datetime

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_KEY = os.environ["ANTHROPIC_API_KEY"]
ALONA_CHAT_ID = 5112530455

CHANNELS = [
    "you_can_know_more","besidamedia","marketing_ukr","gravmarketing",
    "Kukurudza_blog","BrainHubbb","target_pane","cozymarketingua",
    "TakTceClear","marketolog_ukr","JenyaSegeda","digitalnia",
    "utpumene","mflg_agency","umarketer","creativeness_marketing"
]

def fetch_channel_fresh(ch, since_hours=24):
    try:
        req = urllib.request.Request(
            f"https://t.me/s/{ch}",
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", errors="ignore")

        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=since_hours)
        blocks = re.findall(
            r'<div class="tgme_widget_message_wrap[^"]*".*?</div>\s*</div>\s*</div>',
            html, re.DOTALL
        )
        fresh = []
        for block in blocks:
            dt_match = re.search(r'datetime="([^"]+)"', block)
            text_match = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.DOTALL)
            if dt_match and text_match:
                try:
                    dt = datetime.datetime.fromisoformat(dt_match.group(1).replace("Z", "+00:00"))
                    clean = re.sub(r'<[^>]+>', "", text_match.group(1)).strip()
                    if dt >= cutoff and len(clean) > 60:
                        fresh.append(clean)
                except:
                    continue
        return fresh
    except:
        return []

def claude(prompt):
    data = json.dumps({
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 4000,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=data,
        headers={"Content-Type": "application/json", "x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01"}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.loads(r.read())
    if "error" in resp:
        raise RuntimeError(f"Claude API error: {resp['error']}")
    return resp["content"][0]["text"]

def send(text):
    data = json.dumps({"chat_id": ALONA_CHAT_ID, "text": text, "disable_web_page_preview": True}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        data=data, headers={"Content-Type": "application/json; charset=utf-8"}
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

print("Fetching fresh posts (last 24h)...")
all_posts = []
for ch in CHANNELS:
    posts = fetch_channel_fresh(ch)
    for p in posts:
        all_posts.append({"channel": ch, "text": p})
    print(f"  {ch}: {len(posts)} fresh posts")

print(f"Total fresh posts: {len(all_posts)}")

if not all_posts:
    send("Канали мовчать сьогодні 🤫 Повернусь завтра.")
    exit()

today = datetime.date.today().strftime("%d.%m.%Y")
posts_text = "\n---\n".join([f"[{p['channel']}] {p['text'][:500]}" for p in all_posts])

digest_text = claude(f"""Ти — ранковий дайджест для Альони Денисюк, CMO "Мережа Права".

Сьогодні {today}. Ось усі свіжі пости за останні 24 години:

{posts_text}

Твоя задача:
1. Видали рекламу, самопіар авторів і оголошення про вакансії.
2. Якщо кілька постів про одну тему — залиш один, найкраще розкритий.
3. Все решта публікуй — без обмежень по кількості.

Для кожного поста — одне речення з суттю, конкретно і по-людськи. Без води.

Формат:
📌 Ранковий дайджест {today}

1. [одне речення з суттю] — @channelname
2. [одне речення з суттю] — @channelname
...і так далі

В кінці:
⭐ Топ для LinkedIn: [3 номери + одне речення чому]""")

print("Sending digest...")
chunks = []
current = ""
for line in digest_text.split("\n"):
    if len(current) + len(line) + 1 > 3800:
        chunks.append(current)
        current = line
    else:
        current += "\n" + line
if current:
    chunks.append(current)

for chunk in chunks:
    send(chunk.strip())

print(f"Done! {len(all_posts)} fresh posts → sent {len(chunks)} message(s)")
