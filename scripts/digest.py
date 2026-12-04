import urllib.request, urllib.error, json, os, re, datetime, html
from zoneinfo import ZoneInfo

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_KEY = os.environ["ANTHROPIC_API_KEY"]
ALONA_CHAT_ID = 5112530455
MODEL = "claude-sonnet-5-5"

CHANNELS = [
    "you_can_know_more","besidamedia","marketing_ukr","gravmarketing",
    "Kukurudza_blog","BrainHubbb","target_pane","cozymarketingua",
    "TakTceClear","marketolog_ukr","JenyaSegeda","digitalnia",
    "utpumene","mflg_agency","umarketer","creativeness_marketing"
]

# Хто читає і що їй важливо. Оновлювати, коли змінюються пріоритети.
READER = """Альона, CMO групи компаній. Головний бізнес: «Мережа Права», юридична компанія (пенсіонери і військові, ліди через Meta Ads, Google Ads, TikTok, SEO, YouTube, Telegram).
Також веде маркетинг: Агріум (юрпослуги для аграріїв), Фінансова безпека (кредитний напрям), FPL (бухгалтерський супровід бізнесу, B2B).
Команда: Настя Кордас (заступниця по МП, операційка, бюджети), Олександр Тертиця (керівник інтернет-маркетингу: performance, сайт, аналітика), Юлія Омеляненко (комунікації: SMM, YouTube, ЗМІ, партнерства), Саша Тесленко (CRM, розсилки, застосунок).
Що їй важливо зараз: зміни в Meta Ads і Google Ads, особливо правила для юридичних і фінансових послуг; конверсія лідів у клієнтів; бренд-стратегія (працюємо з агенцією iDealers); AI-інструменти для маркетингу; управління командою і найм; B2B-маркетинг для FPL; особистий бренд у LinkedIn (мета: щоб хотіли працювати в її команді)."""

def post_json(url, payload, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} від {url.split('/bot')[0]}: {e.read().decode('utf-8', 'replace')}")

# Запас з урахуванням того, що модель спершу «думає», а вже потім пише текст
def claude(prompt, max_tokens=16000):
    resp = post_json(
        "https://api.anthropic.com/v1/messages",
        {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]},
        {"Content-Type": "application/json", "x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01"},
        timeout=300,
    )
    text = "".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text").strip()
    if not text:
        raise RuntimeError(f"Порожня відповідь моделі: {json.dumps(resp, ensure_ascii=False)[:1000]}")
    return text

def send(text):
    # Telegram обмежує повідомлення 4096 символами, ріжемо по рядках
    chunks, current = [], ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > 3800:
            chunks.append(current)
            current = line
        else:
            current += "\n" + line
    if current.strip():
        chunks.append(current)
    for chunk in chunks:
        post_json(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            {"chat_id": ALONA_CHAT_ID, "text": chunk.strip(), "disable_web_page_preview": True},
            {"Content-Type": "application/json; charset=utf-8"},
            timeout=15,
        )

def fetch_channel(ch, since):
    """Пости каналу, новіші за since. Публічна сторінка t.me/s віддає ~20 постів, тому гортаємо назад."""
    posts, before = [], None
    for _ in range(6):
        url = f"https://t.me/s/{ch}" + (f"?before={before}" if before else "")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"})
            with urllib.request.urlopen(req, timeout=15) as r:
                page = r.read().decode("utf-8", errors="ignore")
        except Exception as e:
            print(f"  {ch}: помилка завантаження ({e})")
            break
        blocks = re.split(r'(?=<div class="tgme_widget_message_wrap)', page)[1:]
        if not blocks:
            break
        oldest_on_page = None
        for block in blocks:
            post_m = re.search(r'data-post="[^"/]+/(\d+)"', block)
            dt_m = re.search(r'datetime="([^"]+)"', block)
            text_m = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.DOTALL)
            if not (post_m and dt_m):
                continue
            dt = datetime.datetime.fromisoformat(dt_m.group(1).replace("Z", "+00:00"))
            oldest_on_page = dt if oldest_on_page is None else min(oldest_on_page, dt)
            if not text_m or dt < since:
                continue
            clean = html.unescape(re.sub(r"<br\s*/?>", "\n", text_m.group(1)))
            clean = re.sub(r"<[^>]+>", "", clean).strip()
            if len(clean) > 60:
                posts.append({"channel": ch, "url": f"https://t.me/{ch}/{post_m.group(1)}", "text": clean})
        ids = [int(x) for x in re.findall(r'data-post="[^"/]+/(\d+)"', page)]
        if not ids or (oldest_on_page and oldest_on_page < since):
            break
        before = min(ids)
    return posts

def collect(since):
    all_posts = []
    for ch in CHANNELS:
        posts = fetch_channel(ch, since)
        print(f"  {ch}: {len(posts)}")
        all_posts += posts
    print(f"Усього постів: {len(all_posts)}")
    return all_posts

def as_text(posts, limit):
    return "\n---\n".join(f"[{p['url']}] {p['text'][:limit]}" for p in posts)

STYLE = """Мова: жива сучасна українська, звертання на «ти». Прості короткі речення. Без тире, без канцеляриту, без метафор. Емодзі тільки ті, що в шаблоні."""

def weekly(now):
    posts = collect(now - datetime.timedelta(days=7))
    if not posts:
        send("За тиждень канали майже мовчали, дайджесту не буде.")
        return
    week = f"{(now - datetime.timedelta(days=7)).strftime('%d.%m')}–{now.strftime('%d.%m')}"
    send(claude(f"""Ти особистий аналітик маркетингових новин.

ДЛЯ КОГО:
{READER}

ЗАВДАННЯ: з постів маркетингових Telegram-каналів за тиждень вибери максимум 5 найкорисніших саме для неї. Краще 3 сильні, ніж 5 посередніх.
Відкидай: рекламу курсів і послуг, самопіар авторів, вакансії, загальні мотиваційні тексти, новини без практичного висновку.
Якщо одна тема в кількох каналах, це сигнал важливості: обʼєднай в один пункт.

ФОРМАТ (лише текст, без вступу і висновку):
📌 Маркетинг за тиждень {week}

1. [Заголовок у 3–6 слів]
Що сталося: [1–2 речення, конкретно, з цифрами, якщо є]
Для нас: [чому це важливо для МП, Агріуму, ФБ чи FPL, назви конкретний бізнес]
Що робити: [конкретна дія або «переслати [імʼя]: [що перевірити]»]
Джерело: [посилання з квадратних дужок]

(і так далі)

💡 Ідея для LinkedIn: [одна тема поста з цього тижня і кут подачі одним реченням, під її особистий бренд]

{STYLE}

ПОСТИ:
{as_text(posts, 700)}"""))

def urgent(now):
    posts = collect(now - datetime.timedelta(hours=24))
    if not posts:
        print("Свіжих постів нема")
        return
    answer = claude(f"""Ти фільтр термінових новин для CMO.

ДЛЯ КОГО:
{READER}

Переглянь пости за добу і знайди лише ТЕРМІНОВЕ: те, що може зламати або суттєво змінити її роботу протягом найближчих днів, якщо вона не дізнається сьогодні. Наприклад: Meta чи Google змінюють правила реклами для юридичних або фінансових послуг; масові блокування кабінетів; збій у трекінгу чи аналітиці; зміна законодавства про рекламу в Україні.
Звичайні новини, тренди, кейси, поради НЕ термінові. Більшість днів термінового нема, це нормально.

Якщо термінового нема, відповідай рівно одним словом: НЕМАЄ

Якщо є, формат (без вступу):
⚠️ Термінове з маркетингових каналів

[Що сталося, 1–2 речення]
Що робити: [дія або кому переслати]
Джерело: [посилання]

{STYLE}

ПОСТИ:
{as_text(posts, 600)}""")
    if answer.strip().upper().startswith("НЕМАЄ"):
        print("Термінового нема, нічого не надсилаю")
    else:
        send(answer)

now = datetime.datetime.now(ZoneInfo("Europe/Kyiv"))
mode = os.environ.get("DIGEST_MODE") or "auto"
if mode == "auto":
    mode = "weekly" if now.weekday() == 0 else "urgent"
print(f"Режим: {mode}")
weekly(now) if mode == "weekly" else urgent(now)
print("Done!")
