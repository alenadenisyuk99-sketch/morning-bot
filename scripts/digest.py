import urllib.request, urllib.error, json, os, re, datetime, html
from zoneinfo import ZoneInfo

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_KEY = os.environ["ANTHROPIC_API_KEY"]
ALONA_CHAT_ID = 5112530455
# Чат Dept Of Marketing & Communications. Поки Альона дивиться превʼю, командна частина йде їй, а не сюди.
TEAM_CHAT_ID = -1002879305150
SEND_TEAM_TO_CHAT = os.environ.get("SEND_TEAM_TO_CHAT") == "true"
MODEL = "claude-sonnet-5-5"

CHANNELS = [
    "you_can_know_more","besidamedia","marketing_ukr","gravmarketing",
    "Kukurudza_blog","BrainHubbb","target_pane","cozymarketingua",
    "TakTceClear","marketolog_ukr","JenyaSegeda","digitalnia",
    "utpumene","mflg_agency","umarketer","creativeness_marketing","mmr_ua"
]

# Хто читає і що їй важливо. Оновлювати, коли змінюються пріоритети.
READER = """Альона, CMO групи компаній. Головний бізнес: «Мережа Права», юридична компанія (пенсіонери і військові, ліди через Meta Ads, Google Ads, TikTok, SEO, YouTube, Telegram).
Також веде маркетинг: Агріум (юрпослуги для аграріїв), Фінансова безпека (кредитний напрям), FPL (бухгалтерський супровід бізнесу, B2B).
Команда: Настя Кордас (заступниця по МП, операційка, бюджети), Олександр Тертиця (керівник інтернет-маркетингу: performance, сайт, аналітика), Юлія Омеляненко (комунікації: SMM, YouTube, ЗМІ, партнерства), Саша Тесленко (CRM, розсилки, застосунок).
Що їй важливо зараз: зміни в Meta Ads і Google Ads, особливо правила для юридичних і фінансових послуг; конверсія лідів у клієнтів; бренд-стратегія (працюємо з агенцією iDealers); AI-інструменти для маркетингу; управління командою і найм; B2B-маркетинг для FPL; особистий бренд у LinkedIn (мета: щоб хотіли працювати в її команді)."""

# Кого тегати в командному дайджесті. Новий напрям = новий рядок.
ROSTER = {
    "video": {"emoji": "🎬", "tags": ["@TwoNbureau", "@Oleksii_Khimich"],
              "about": "відеооператори-монтажери YouTube-каналу: зйомка, монтаж, прийоми й трюки, AI для зйомки і монтажу, зміни YouTube"},
    "smm": {"emoji": "📱", "tags": ["@lunechett", "@nastia1402"],
            "about": "SMM-спеціалістки: Instagram, Facebook, Telegram, TikTok; створення контенту, тренди, AI-інструменти для соцмереж, контент-плани, зміни алгоритмів"},
    "crm": {"emoji": "💌", "tags": ["@alexandrateslenko"],
            "about": "CRM і retention: email і Viber-розсилки, прогріви, CRM, сегментація, персоналізація, бонусні й реферальні програми, мобільний застосунок, робота з базою"},
    "lead": {"emoji": "🎯", "tags": ["@mononog"],
             "about": "Настя Кордас, головний маркетолог Мережі Права і майбутня заступниця CMO: великі стратегічні рішення, бренд, маркетинг-менеджмент, планування і бюджети"},
    "perf": {"emoji": "📈", "tags": ["@tertitsia1986"],
             "about": "Олександр Тертиця, керівник інтернет-маркетингу: performance і digital: Meta Ads, Google Ads, TikTok Ads, ChatGPT Ads, AI для лідогенерації, сайт і конверсія, наскрізна аналітика, усе, що посилює ліди"},
    "comms": {"emoji": "🗣", "tags": ["@yuliiaomelianenko"],
              "about": "Юлія Омеляненко, керівниця комунікацій: стратегічне про YouTube і соцмережі (зміни алгоритмів), комунікації бренду, позиціонування, репутація, PR, партнерства, робота з інфлюенсерами"},
    "strategy": {"emoji": "🧭", "tags": ["@wladyslav_kr"],
                 "about": "маркетолог нових напрямів (B2C кредитні послуги і B2B аграрне право): лише найважливіше і стратегічне: дослідження аудиторії, позиціонування, розвиток бренду, B2B і B2C-просування"},
}

# Разові вступи до командного дайджесту
INTROS = {
    datetime.date(2026, 12, 7): "Привіт, команда! Відтепер щопонеділка я надсилатиму вам добірку корисних новин з маркетингу і заходи на тиждень. Прочитайте, будь ласка, і напишіть тут, чи корисно.",
}

# Мережеві збої (14.12.2026 «Connection reset by peer» на запиті до Claude) і перевантаження API повторюємо до 3 разів
def post_json(url, payload, headers, timeout, attempts=3):
    import time
    for i in range(attempts):
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', 'replace')
            if e.code in (429, 500, 502, 503, 529) and i < attempts - 1:
                print(f"HTTP {e.code}, повтор через {30 * (i + 1)} с"); time.sleep(30 * (i + 1)); continue
            raise RuntimeError(f"HTTP {e.code} від {url.split('/bot')[0]}: {body}")
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if i < attempts - 1:
                print(f"Мережевий збій ({e}), повтор через {30 * (i + 1)} с"); time.sleep(30 * (i + 1)); continue
            raise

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

def claude_json(prompt):
    text = claude(prompt)
    return json.loads(text[text.find("{"):text.rfind("}") + 1])

def send(text, chat_id=ALONA_CHAT_ID, parse_html=False):
    # Telegram обмежує повідомлення 4096 символами. Ріжемо по порожніх рядках, щоб не розірвати HTML-тег
    chunks, current = [], ""
    for block in text.split("\n\n"):
        if current and len(current) + len(block) + 2 > 3800:
            chunks.append(current)
            current = block
        else:
            current = f"{current}\n\n{block}" if current else block
    if current.strip():
        chunks.append(current)
    for chunk in chunks:
        payload = {"chat_id": chat_id, "text": chunk.strip(), "disable_web_page_preview": True}
        if parse_html:
            payload["parse_mode"] = "HTML"
        post_json(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", payload,
                  {"Content-Type": "application/json; charset=utf-8"}, timeout=15)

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
            # Посилання на першоджерело: з тексту поста і з превʼю лінка, без посилань на сам Telegram
            hrefs = re.findall(r'href="(https?://[^"]+)"', text_m.group(1))
            preview = re.search(r'class="tgme_widget_message_link_preview"[^>]*href="(https?://[^"]+)"', block)
            if preview:
                hrefs.append(preview.group(1))
            links = []
            for h in hrefs:
                # У сторінці Telegram посилання бувають закодовані двічі (&amp;amp;)
                h = html.unescape(html.unescape(h))
                if not re.match(r"https?://(t\.me|telegram\.(me|org))/", h) and h not in links:
                    links.append(h)
            if len(clean) > 60:
                posts.append({"channel": ch, "url": f"https://t.me/{ch}/{post_m.group(1)}", "text": clean, "links": links[:3]})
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

# Сайти з RSS (14–15.12.2026: Альона просила не обмежуватись Telegram, брати й іноземні джерела).
# Ad Age блокує ботів, тому через Google News. Заходи: календар DOU з тегом Marketing.
FEEDS = {"vctr.media": "https://vctr.media/ua/feed/",
         "Netpeak Journal": "https://netpeak.net/uk/blog/rss/", "Livepage": "https://livepage.ua/feed/",
         "HubSpot": "https://blog.hubspot.com/marketing/rss.xml", "Seafoam": "https://www.seafoammedia.com/rss.xml",
         "Because of Marketing": "https://becauseofmarketing.com/feed/",
         "Ad Age": "https://news.google.com/rss/search?q=site:adage.com+when:7d&hl=en-US&gl=US&ceid=US:en",
         "DOU-календар": "https://dou.ua/calendar/feed/Marketing/"}

def _clean(x):
    x = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", x or ""))
    return html.unescape(re.sub(r"<[^>]+>", " ", x)).strip()

def fetch_feeds(since):
    from email.utils import parsedate_to_datetime
    out = []
    for name, url in FEEDS.items():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  {name}: недоступний ({e})")
            continue
        n = 0
        for it in re.findall(r"<item>(.*?)</item>", raw, re.S)[:25]:
            def g(tag):
                m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S)
                return m.group(1) if m else ""
            title, link, desc, pub = _clean(g("title")), _clean(g("link")), _clean(g("description")), g("pubDate").strip()
            if pub and name != "DOU-календар":
                try:
                    if parsedate_to_datetime(pub) < since:
                        continue
                except Exception:
                    pass
            if not link or not title:
                continue
            desc = re.sub(r"\s+", " ", desc)[:500]
            out.append({"url": link, "text": f"[{name}] {title}. {desc}", "links": [link]})
            n += 1
        print(f"  {name}: {n}")
    return out

def as_text(posts, limit):
    out = []
    for p in posts:
        links = (" ПОСИЛАННЯ: " + " ".join(p.get("links", []))) if p.get("links") else ""
        out.append(f"[ПОСТ: {p['url']}]{links}\n{p['text'][:limit]}")
    return "\n---\n".join(out)

STYLE = """Мова: жива сучасна українська, звертання на «ти». Прості короткі речення. Без тире, без канцеляриту, без метафор."""

def pick_url(item, posts):
    """Посилання на першоджерело, якщо модель дала справжнє з поста; інакше сам пост у Telegram."""
    known_posts = {p["url"]: p for p in posts}
    known_links = {l for p in posts for l in p.get("links", [])}
    url = item.get("url", "")
    if url in known_links:
        return url
    post = known_posts.get(item.get("post", ""))
    if post and post.get("links"):
        return post["links"][0]
    return item.get("post") if item.get("post") in known_posts else ""

def esc(s):
    return html.escape(str(s or ""), quote=False)

def weekly(now):
    posts = collect(now - datetime.timedelta(days=7)) + fetch_feeds(now - datetime.timedelta(days=7))
    if not posts:
        send("За тиждень канали майже мовчали, дайджесту не буде.")
        return
    week = f"{(now - datetime.timedelta(days=7)).strftime('%d.%m')}–{now.strftime('%d.%m')}"
    next_week = f"{now.strftime('%d.%m')}–{(now + datetime.timedelta(days=6)).strftime('%d.%m')}"
    roster_text = "\n".join(f'- "{k}": {v["about"]}' for k, v in ROSTER.items())
    data = claude_json(f"""Ти аналітик маркетингових новин для команди юридичної компанії.

КОМАНДА І ЇЇ КОНТЕКСТ:
{READER}

ХТО ЩО ЧИТАЄ (ключі для поля who):
{roster_text}

ЗАВДАННЯ. З постів маркетингових Telegram-каналів, статей українських і іноземних медіа та календаря заходів за тиждень зроби добірки.

1. "team": до 10 новин, які реально стануть у пригоді комусь із команди в роботі. Кожна новина має конкретного адресата з переліку вище. Немає адресата, не бери новину. Пройдись по кожному адресату і подумай, що з тижня корисно саме йому: зміни в рекламних кабінетах, соцмережах і YouTube, поради з контенту, кейси брендів, AI-інструменти, PR і репутація, CRM і розсилки. Бери і українські, і іноземні джерела; іноземні переказуй українською. Зазвичай набирається 7–10. Для "strategy" бери максимум одну, тільки справді вагому. Новини про платформи реклами і лідген адресуй "lead".
2. "cmo": максимум 3 новини для самої Альони (стратегія, платформи, правила реклами, бренд), які не повторюють "team".
3. "linkedin": одна ідея поста для її особистого бренду з цього тижня, одним-двома реченнями.
4. "events": заходи з {now.strftime('%d.%m.%Y')} по {(now + datetime.timedelta(days=42)).strftime('%d.%m.%Y')} включно: конференції, вебінари, офлайн-зустрічі, старти курсів, відкриті набори на програми. Беруться і з Telegram, і з DOU-календаря. Тільки ті, де є дата в цьому проміжку або відкритий набір. Кожному заходу адресат з переліку; заходи не про маркетинг, комунікації, контент, AI для маркетингу чи бренд роботодавця не бери. Рекламні пости тут підходять. Максимум 10, спершу ті, що цього тижня. Для кожного "soon": true, якщо захід після {(now + datetime.timedelta(days=6)).strftime('%d.%m.%Y')}, інакше false.

Для новин ("team" і "cmo") відкидай рекламу курсів і послуг, самопіар авторів, вакансії, меми без практичної користі, новини без висновку.
Якщо одна тема в кількох каналах, обʼєднай.

Для кожної новини:
- "title": 3–7 слів, суть, без емодзі;
- "summary": 1–2 короткі речення, що сталося і чим корисно, з цифрами, якщо є. Якщо є що порадити, то легко, як підказка колеги, а не наказ: «варто…», «можна було б…», «краще буде, якщо…». Без наказового способу («зробіть», «маркуйте», «перевірте»);
- "post": точне посилання з [ПОСТ: ...];
- "url": посилання на першоджерело з «ПОСИЛАННЯ:» цього поста, якщо воно веде на саму новину (сайт, блог, дослідження, офіційне оголошення). Якщо такого нема, порожній рядок.
- для "team" і "events" ще "who": список ключів адресатів;
- для "events" ще "date": коротко дата, час, формат і ціна, якщо її вказано, наприклад «9.12, 18:30, онлайн, безкоштовно» або «старт 10.12, $10».

{STYLE}

Відповідай ТІЛЬКИ JSON такого вигляду:
{{"team": [{{"title": "", "summary": "", "post": "", "url": "", "who": [""]}}],
  "cmo": [{{"title": "", "summary": "", "post": "", "url": ""}}],
  "events": [{{"date": "", "title": "", "summary": "", "post": "", "url": "", "who": [""], "soon": false}}],
  "linkedin": ""}}

ПОСТИ:
{as_text(posts, 700)}""")

    team_blocks = [f"📌 <b>Корисне для команди · {week}</b>"]
    if now.date() in INTROS:
        team_blocks.insert(0, esc(INTROS[now.date()]))
    for item in data.get("team", []):
        who = [w for w in item.get("who", []) if w in ROSTER]
        if not who:
            continue
        tags = " ".join(t for w in who for t in ROSTER[w]["tags"])
        url = pick_url(item, posts)
        more = f'<a href="{esc(url)}">Детальніше</a> · ' if url else ""
        team_blocks.append(f'{ROSTER[who[0]]["emoji"]} <b>{esc(item.get("title"))}</b>\n{esc(item.get("summary"))}\n{more}{tags}')

    events, later = [], []
    for item in data.get("events", []):
        who = [w for w in item.get("who", []) if w in ROSTER]
        if not who:
            continue
        tags = " ".join(dict.fromkeys(t for w in who for t in ROSTER[w]["tags"]))
        url = pick_url(item, posts)
        more = f'<a href="{esc(url)}">Деталі</a> · ' if url else ""
        (later if item.get("soon") else events).append(f'<b>{esc(item.get("date"))} · {esc(item.get("title"))}</b>\n{esc(item.get("summary"))}\n{more}{tags}')
    # Заходи йдуть окремим повідомленням після новин: спершу цей тиждень, потім наперед
    event_blocks = ([f"🗓 <b>Заходи на тиждень · {next_week}</b>"] + events) if events else []
    if later:
        event_blocks += ([] if events else ["🗓 <b>Заходи</b>"]) + ["⏭ <b>Наперед, щоб встигнути зареєструватись</b>"] + later

    cmo_blocks = [f"🧭 <b>Тобі на тиждень · {week}</b>"]
    for item in data.get("cmo", []):
        url = pick_url(item, posts)
        more = f'\n<a href="{esc(url)}">Детальніше</a>' if url else ""
        cmo_blocks.append(f'<b>{esc(item.get("title"))}</b>\n{esc(item.get("summary"))}{more}')
    if data.get("linkedin"):
        cmo_blocks.append(f'💡 <b>Ідея для LinkedIn</b>\n{esc(data["linkedin"])}')

    for blocks in (team_blocks, event_blocks):
        if len(blocks) <= 1:
            continue
        if SEND_TEAM_TO_CHAT:
            send("\n\n".join(blocks), chat_id=TEAM_CHAT_ID, parse_html=True)
        else:
            send("👀 <i>Превʼю: так це виглядатиме в чаті маркетингу</i>\n\n" + "\n\n".join(blocks), parse_html=True)
    send("\n\n".join(cmo_blocks), parse_html=True)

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
Джерело: [посилання на першоджерело з «ПОСИЛАННЯ:», якщо є, інакше на пост]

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
