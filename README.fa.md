# pastebin-service — پیست‌بین میزبانی‌شدهٔ خودت، با ربات تلگرام و داشبورد Grafana

**فارسی** · [English](README.md)

پیست‌بین شخصی: پیست می‌سازی، یک کلید اشتراک ۸ کاراکتری می‌گیری، آن را در `/view/<key>` می‌خوانی و
با توکنی که لحظهٔ ساخت گرفتی حذفش می‌کنی. FastAPI داده را در PostgreSQL نگه می‌دارد، Redis پنجرهٔ
محدودیت نرخ هر IP را دارد، Prometheus اپ را اسکرپ می‌کند و Grafana داشبورد همراه مخزن را نشان
می‌دهد. nginx فرانت استاتیک را سرو و API را پروکسی می‌کند، و یک ربات تلگرام همان کارها را از چت
انجام می‌دهد. یک `docker compose up -d` هر شش سرویس را روی یک میزبان بالا می‌آورد.

## در یک نگاه

| | |
|---|---|
| چیست | CRUD پیست + صفحهٔ اشتراک، انقضا، جست‌وجو، محدودیت نرخ، متریک، ربات تلگرام |
| کجا اجرا می‌شود | یک میزبان، شبکهٔ bridge در compose: nginx `:80`، بک‌اند `127.0.0.1:8000`، Prometheus `127.0.0.1:9090`، Grafana `:3000` |
| وضعیت | تگ `v1.0.0` (`d66a896`)؛ CI روی `master` نتیجهٔ `success`؛ بازبینی دوباره ۲۷ نوامبر ۲۰۲۶ (۲۳ تست، استک بالا) |
| مالک / دسترسی | mmallaki / عمومی — `github.com/mmallaki/pastebin-service`، شاخهٔ `master` |

## چطور سرهم می‌شود

```mermaid
flowchart LR
    browser[مرورگر] --> nginx[nginx :80 — استاتیک + پروکسی]
    nginx --> backend[FastAPI :8000]
    bot[ربات تلگرام — run_bot.py] --> backend
    backend --> pg[(PostgreSQL 16 — پیست‌ها)]
    backend --> redis[(Redis 7 — محدودیت نرخ)]
    prom[Prometheus :9090] -->|اسکرپ /metrics هر ۱۵ ثانیه| backend
    graf[Grafana :3000] -->|کوئری| prom
    bot -->|کوئری| prom
```

تنها نویسندهٔ PostgreSQL بک‌اند است. تنها سطح عمومی nginx است: `/` پوشهٔ `frontend/` را سرو
می‌کند و `/api/`، `/view/`، `/health`، `/docs` و `/metrics` پروکسی می‌شوند. پورت loopback بک‌اند و
Prometheus برای خود میزبان‌اند: ربات و داشبورد از همان راه به آن‌ها می‌رسند، نه از nginx.

## نقشهٔ مخزن

| مسیر | نقش |
|---|---|
| `backend/app/main.py` | سیم‌کشی اپ: میدل‌ورها، روترها، `/health` و `/health/ready`، `/view/{key}`، مهاجرت‌ها موقع شروع، حلقهٔ پاک‌سازی هر ۶۰ ثانیه |
| `backend/app/api/v1/routes.py` | هفت مسیر REST؛ حذف نیاز به `X-Delete-Token` یا `X-Admin-Key` دارد |
| `backend/app/services/` | `PasteService` (ساخت/خواندن/فهرست/حذف/آمار) و پاک‌سازی پیست‌های منقضی |
| `backend/app/middleware/` | محدودیت نرخ پنجرهٔ لغزان هر IP (Redis) و متریک درخواست‌ها |
| `backend/app/bot/` | هندلرهای تلگرام، کوئری‌های Prometheus، قالب پیام |
| `backend/app/models/`، `schemas/`، `constants.py` | مدل `Paste`، شکل‌های Pydantic، `SUPPORTED_LANGUAGES`، `MAX_PASTE_SIZE` |
| `backend/alembic/` | مهاجرت‌های اسکیما؛ `0001` نسخهٔ پایهٔ idempotent است |
| `backend/tests/` | ۲۳ تست pytest (httpx روی اپ ASGI، SQLite، Redis دیتابیس ۱۵) |
| `backend/templates/share_view.html` | صفحهٔ `/view/<key>` |
| `frontend/` | SPA با جاوااسکریپت خالص که nginx سرو می‌کند |
| `monitoring/` | تنظیم اسکرپ Prometheus، provisioning و JSON داشبورد Grafana |
| `k8s/`، `nginx/` | مانیفست‌های کلاستر و ایمیج nginx که CI می‌سازد |
| `.github/workflows/ci.yml` | pytest روی push/PR؛ ساخت و push ایمیج روی `master` و تگ‌های `v*` |

## اجرا

```bash
git clone https://github.com/mmallaki/pastebin-service.git
cd pastebin-service
cp backend/.env.example backend/.env      # لازم است: هر سرویس آن را با env_file می‌خواند
$EDITOR backend/.env                      # POSTGRES_PASSWORD و ADMIN_API_KEY را بگذار

docker compose up -d                      # nginx، backend، postgres، redis، prometheus، grafana
curl -s http://127.0.0.1/health           # {"status":"healthy","version":"1.0.0"}
curl -s http://127.0.0.1/health/ready     # {"status":"ready","database":true,"redis":true,...}
```

| سرویس | آدرس |
|---|---|
| فرانت | `http://127.0.0.1/` |
| API / Swagger / ReDoc | `http://127.0.0.1/api/v1/…`، `/docs`، `/redoc` |
| سلامت / آمادگی | `http://127.0.0.1/health`، `/health/ready` |
| بک‌اند (loopback، برای `run_bot.py`) | `http://127.0.0.1:8000` |
| Prometheus / Grafana | `http://127.0.0.1:9090`، `http://127.0.0.1:3000` (`admin` / `GRAFANA_ADMIN_PASSWORD`، پیش‌فرض `admin`) |

`127.0.0.1` بنویس، نه `localhost`: در بعضی تنظیم‌های ویندوز/مک `localhost` اول به `::1` تبدیل
می‌شود و پورت‌های IPv4 داکر تایم‌اوت می‌دهند. نام کانتینرها ثابت است (`pastebin-backend`،
`pastebin-postgres`، …): `docker logs -f pastebin-backend`،
`docker exec -it pastebin-postgres psql -U pastebin`.

بدون داکر (برای ربات یا حلقهٔ دیباگ):

```bash
cd backend && python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000     # به PostgreSQL و Redis روی 127.0.0.1 نیاز دارد
python3 run_bot.py                            # ربات مستقل، backend/.env را می‌خواند
```

## بررسی

هر ردیف زیر در ۲۷ نوامبر ۲۰۲۶ روی استک compose همین میزبان اجرا شد:

| بررسی | انتظار | دیده شد |
|---|---|---|
| `curl -s 127.0.0.1/health` | `{"status":"healthy","version":"1.0.0"}` | ۲۰۰ |
| `curl -s 127.0.0.1/health/ready` | ۲۰۰، `database` و `redis` هر دو true | `{"status":"ready","database":true,"redis":true}` |
| `POST /api/v1/pastes` | ۲۰۱، `share_key` هشت‌کاراکتری، `delete_token`، `expires_at` | ۲۰۱، همه موجود |
| `DELETE` بدون توکن / با توکن غلط | ۴۰۳ | ۴۰۳، ۴۰۳ |
| `DELETE` با `X-Delete-Token` → خواندن دوباره | ۲۰۴ → ۴۰۴ | ۲۰۴ → ۴۰۴ |
| هدرهای محدودیت نرخ | `x-ratelimit-limit: 60`، `x-ratelimit-hourlimit: 1000` | موجود، `remaining` کاهشی |
| `GET /api/v1/languages`، `/api/v1/stats` | ۲۲ زبان، ۲۰۰ | ۲۲، ۲۰۰ |
| `GET :8000/metrics` | `pastebin_total_pastes`، `http_requests_total`، هیستوگرام تأخیر | هر سه موجود |
| `GET :9090/api/v1/targets` | هر دو تارگت `up` | `pastebin-backend` و `prometheus` هر دو up |
| `GET :3000/api/health` | ۲۰۰، دیتابیس `ok` | ۲۰۰، `ok` |
| `cd backend && python -m pytest tests/ -q` | همه قبول | `23 passed` در ۳٫۳ ثانیه |

تست‌ها به Redis روی `127.0.0.1:6379` نیاز دارند (دیتابیس ۱۵ را خالی می‌کنند) — CI آن را به‌صورت
service دارد؛ محلی `docker compose up -d redis` پورت را publish نمی‌کند، پس یا پورتش را باز کن یا
`docker run -p 6379:6379 redis:7-alpine` اجرا کن. CI:
<https://github.com/mmallaki/pastebin-service/actions> — ورک‌فلوی `CI/CD` روی `master`، نتیجهٔ
`success`، اجرای `33265275279` روی `d66a896`.

## API

| متد | مسیر | کار |
|---|---|---|
| POST | `/api/v1/pastes` | ساخت — `title`، `content` (≤۱ مگابایت)، `language`، `expiration`؛ `delete_token` برمی‌گرداند |
| GET | `/api/v1/pastes/{id}` | خواندن با UUID |
| GET | `/api/v1/view/{share_key}` | خواندن با کلید اشتراک، `views` یکی بالا می‌رود |
| GET | `/api/v1/pastes?search=&language=&page=&per_page=` | فهرست صفحه‌بندی‌شده (پیش‌فرض ۲۰، حداکثر ۱۰۰) |
| DELETE | `/api/v1/pastes/{id}` | ۲۰۴ با `X-Delete-Token` (همان پیست) یا `X-Admin-Key` (هر پیست)؛ وگرنه ۴۰۳ |
| GET | `/api/v1/stats` | کل، امروز، زبان‌های پرتکرار |
| GET | `/api/v1/languages` | همان ۲۲ شناسهٔ highlight.js |
| GET | `/health`، `/health/ready`، `/metrics`، `/view/{key}` | زنده‌بودن، آمادگی (DB + Redis)، متن Prometheus، صفحهٔ اشتراک |

انقضا: `10min`، `1hr`، `1day` (پیش‌فرض)، `1week`، `never`. محدودیت نرخ: ۶۰ در دقیقه و ۱۰۰۰ در
ساعت برای هر IP، شمارش در Redis، گزارش در هدرهای `X-RateLimit-*`.

```bash
curl -X POST http://127.0.0.1/api/v1/pastes -H 'Content-Type: application/json' \
  -d '{"title":"Hello","content":"print(1)","language":"python","expiration":"1day"}'
```

## ربات تلگرام

دستورها: `/start` `/help` `/status` `/stats` `/requests` `/create <text>` `/view <key>`
`/list` `/delete <key>` `/languages`. `/status` از `/health/ready` می‌خواند، `/requests` از
Prometheus، و `/delete` از `X-Admin-Key` استفاده می‌کند — پس برای کار کردنش `ADMIN_API_KEY` باید
تنظیم باشد. `TELEGRAM_BOT_TOKEN` و `TELEGRAM_CHAT_ID` را در `backend/.env` بگذار؛ در شبکهٔ بلاک‌شده
راه رسمی اجرای مستقل است (`HTTPS_PROXY=socks5://…` و `run_bot.py` متغیرهای پروکسی را از محیط پاک
می‌کند، یعنی آن متغیر فقط روی ربات داخل کانتینر اثر دارد).

## اسکیما و انتشار

- تغییر اسکیما با Alembic است؛ اپ موقع شروع `alembic upgrade head` را اجرا می‌کند و بین رپلیکاها
  با advisory lock پستگرس (`727411`) سریال می‌شود. نسخهٔ اعمال‌شده را ویرایش نکن؛ نسخهٔ تازه بساز.
  `cd backend && alembic revision --autogenerate -m "…"` و بعد `alembic upgrade head`.
- CI ایمیج‌های `mmallaki13/pastebin-backend` و `…/pastebin-nginx` را با تگ `sha-<short>` روی هر push
  به `master`، با `latest` روی `master` و با `<version>` روی تگ `v*` منتشر می‌کند. تگ `v1.0.0` هست.
- `./k8s/deploy.sh` مانیفست‌های کلاستر را اعمال می‌کند؛ CI آن‌ها را اجرا نمی‌کند، پس تا وقتی کسی
  روی کلاستر واقعی اجرا نکند، تست‌نشده حساب می‌شوند.

## تصمیم‌هایی که راحت اشتباه می‌شوند

- **شبکهٔ bridge با نام سرویس‌ها، نه `network_mode: host`.** در compose مقادیر
  `POSTGRES_SERVER=postgres` و `REDIS_HOST=redis` ست شده‌اند؛ پیش‌فرض `.env` برای اجرای روی میزبان
  `127.0.0.1` است. قاطی کردن این دو، بک‌اندی می‌دهد که بالا می‌آید و بعد به دیتابیس نمی‌رسد.
- **حذف مجاز است، نه آزاد.** پیست فقط با `delete_token` خودش یا کلید ادمین حذف می‌شود؛ هر دو با
  `secrets.compare_digest` مقایسه می‌شوند. توکن فقط یک‌بار، لحظهٔ ساخت، برگردانده می‌شود.
- **پورت بک‌اند عمداً روی loopback publish شده** — `127.0.0.1:8000` برای `run_bot.py` است، متریک‌ها
  روی `127.0.0.1:9090` می‌مانند و تنها شنوندهٔ عمومی nginx است.
- **`/health` زنده‌بودن است، `/health/ready` حقیقت.** فقط دومی PostgreSQL و Redis را لمس می‌کند؛
  استفاده از `/health` برای readiness، دیتابیس مرده را پنهان می‌کند.
- **محدودیت نرخ پنجرهٔ لغزان هر IP در Redis است.** ری‌استارت Redis همهٔ پنجره‌ها را صفر می‌کند؛ دو
  بک‌اند فقط چون Redis مشترک دارند شمارندهٔ مشترک دارند.

## وضعیت و بعد

وضعیت فعلی: `HANDOFF.md`. کارهای باز: `docs/OPEN-ITEMS.md` (از ارزان به گران). چرا این‌طور ساخته
شده: `docs/ARCHITECTURE.md`.

## از کجا شروع به خواندن کن

۱. `AGENTS.md` — نقشهٔ فایل‌ها و قاعده‌های سخت
۲. `HANDOFF.md` — کار کجا متوقف شده
۳. `docs/OPEN-ITEMS.md` — قدم بعدی
