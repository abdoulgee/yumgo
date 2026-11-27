# Yumgo — Deployment & Infrastructure Handoff

This file is context for a Claude Code session working on the **Yumgo escrow platform**.
It records how the app is deployed on the VPS and, most importantly, describes a
**live bug** to fix (see "CURRENT BUG" at the bottom — start there).

---

## What the app is

Yumgo is a manual crypto escrow platform (see the project README for full detail).

- **Backend:** FastAPI, SQLAlchemy 2, Pydantic v2, Alembic. SQLite by default.
- **Frontend:** Vite + React 18 (built to static files).
- **Realtime:** a WebSocket "hub" that keeps state **in process memory**.
- **Rate limiter:** also keeps state **in process memory** (fixed-window).
- Chat, escrow status, presence, typing, wallet-address display all depend on
  the WebSocket working.

---

## How it is deployed on the VPS

**Host:** Ubuntu Server 24 LTS, on a DatabaseMart **shared IP** VPS.
- Public IP: `93.127.141.225`
- Internal IP: `192.168.122.30`
- SSH: port `10045` (mapped), user `administrator`
- Project lives at: `/home/administrator/yumgo/` (backend at `backend/`, frontend source at `frontend/`)
- Built frontend served from: `/var/www/yumgo/`

Because it's a **shared IP**, ports 80/443 are not directly usable, and inbound
ports are limited. Everything is reached via outbound tunnels, not inbound web ports.

### The four services (all systemd, all survive reboot)

| Service        | What it does                                  | Listens on            |
| -------------- | --------------------------------------------- | --------------------- |
| `yumgo-api`    | FastAPI backend (uvicorn, **single worker**)  | `127.0.0.1:8000`      |
| `nginx`        | Serves frontend + proxies `/api` and `/ws`    | `127.0.0.1:8082`      |
| `tor`          | Tor hidden service (`.onion`)                 | maps onion:80 → 8082  |
| `cloudflared`  | Cloudflare Tunnel for the clear-net domain    | tunnel → 8082         |

**Traffic flow:** user → (`yumgo.site` via Cloudflare tunnel **or** `.onion` via Tor)
→ nginx on `127.0.0.1:8082` → static frontend, and `/api` + `/ws` proxied to
uvicorn on `127.0.0.1:8000`.

### nginx config (`/etc/nginx/sites-available/yumgo`)

Serves `/var/www/yumgo`, SPA fallback to `index.html`, and:
- `location /api/` → `proxy_pass http://127.0.0.1:8000;`
- `location /ws/`  → proxy with `Upgrade`/`Connection "upgrade"` headers, `proxy_http_version 1.1`, `proxy_read_timeout 3600s`

### Cloudflare tunnel (`/etc/cloudflared/config.yml`)

- tunnel id: `b4952cc2-0de3-4f63-8201-9c6b50a45a86`
- credentials-file: `/home/administrator/.cloudflared/b4952cc2-...json`
- ingress: `yumgo.site` → `http://127.0.0.1:8082`, else `http_status:404`

### Key config facts

- Backend runs with `APP_ENV=development` (chosen so it boots over http for the
  `.onion`; the app's production guards refuse http origins / `COOKIE_SECURE=false`).
- Frontend built with `VITE_API_BASE_URL=""` so it calls `/api` same-origin (nginx routes it).
- Admin account is recreated on every boot from `ESCROW_ADMIN_USERNAME` /
  `ESCROW_ADMIN_PASSWORD` in `backend/.env`. Restart = rotate.
- `backend/.env` on the server holds the real `SECRET_KEY`, admin password, and
  the database. **Never overwrite it from a local `.env`.**

---

## How to deploy updates (no crash)

**Frontend (rebuild, then sync static files — no restart needed):**
```bash
# on dev machine, in frontend/
VITE_API_BASE_URL="" npm run build
rsync -avz --delete -e "ssh -p 10045" dist/ administrator@93.127.141.225:/var/www/yumgo/
```

**Backend (sync source, then restart — exclude venv/env/data):**
```bash
rsync -avz -e "ssh -p 10045" \
  --exclude '.venv' --exclude '__pycache__' --exclude '.env' --exclude 'data' \
  backend/ administrator@93.127.141.225:/home/administrator/yumgo/backend/
# then on the server:
cd ~/yumgo/backend && source .venv/bin/activate
pip install -r requirements.txt   # only if deps changed
alembic upgrade head              # only if models changed
sudo systemctl restart yumgo-api
sudo systemctl status yumgo-api --no-pager   # confirm active (running)
```

**Debugging the backend:** `sudo journalctl -u yumgo-api -n 50 --no-pager`
**Debugging the tunnel:** `sudo journalctl -u cloudflared -n 50 --no-pager`

---

## CURRENT BUG — fix this

**Symptom:** The app worked when first deployed. After a few days:
- Opening an escrow shows **"connecting… reconnecting…"** forever.
- Buyer / seller / admin **cannot chat**.
- **Wallet addresses no longer display** to the buyer for funding.

**What all three have in common:** they are the exact features that depend on the
**WebSocket** (`/ws`). Chat, live escrow state, and the wallet-address panel are
driven by the realtime socket. The page loads (static frontend is fine), but the
socket never establishes — so it loops connecting/reconnecting, and any data that
arrives over the socket (including the wallet panel state) never populates.

**This is very likely infra/deployment, not app logic — the app code didn't change.**
Prioritise these suspects in order:

1. **WebSocket auth ticket flow.** The client calls `POST /api/escrows/{id}/chat/ticket`
   for a 60-second token, then connects `WS /ws/escrows/{id}?ticket=...`. If tickets
   are failing (clock skew, expiry, or the POST 401ing because the access token
   expired and refresh is failing over the tunnel), the socket will loop. Check:
   - `journalctl -u yumgo-api` for repeated `/ws` or `/ticket` errors.
   - In browser devtools → Network → WS: what status/close code does the socket get?

2. **Refresh-token / cookie problem after a few days.** Refresh tokens rotate and a
   replayed/expired one **revokes the whole token family** (by design). If cookies
   aren't persisting correctly across the tunnel (SameSite/Secure/domain mismatch
   between `yumgo.site` and the dev-mode `http` cookie settings), sessions silently
   die after the refresh window — which fits "worked for a few days, then broke."
   Check `COOKIE_SECURE`, `FRONTEND_URL`, `CORS_ORIGINS` vs the actual origin the
   browser uses (`https://yumgo.site`).

3. **Single-worker / in-memory state got wiped or wedged.** The WS hub and rate
   limiter live in process memory. If `yumgo-api` restarted (OOM, crash, or a
   deploy) the in-memory rooms reset — usually reconnect recovers, but if the
   **rate limiter** is now blocking the reconnect storm (many reconnect attempts →
   429s on `/ticket` or `/ws`), that would keep it stuck. Check for 429s in the log.
   Note: the README warns this app must run **exactly one worker**; confirm the
   systemd unit didn't get changed to multiple workers.

4. **`proxy_read_timeout` / nginx WS upgrade regression.** If the nginx site config
   was edited, confirm the `/ws/` block still has the `Upgrade`/`Connection`
   headers and a long `proxy_read_timeout`. Without them the socket dies ~60s in.

5. **Disk full / SQLite locked.** After days of logs + chat images, a full disk or a
   locked SQLite db can make writes (ticket issue, message insert) fail. Check
   `df -h` and `journalctl` for `database is locked`.

**Fast triage commands (run on the VPS):**
```bash
sudo systemctl status yumgo-api --no-pager
sudo journalctl -u yumgo-api -n 100 --no-pager
curl http://127.0.0.1:8000/api/health          # should be {"status":"ok",...}
df -h                                            # disk space
grep -E "APP_ENV|COOKIE_SECURE|FRONTEND_URL|CORS_ORIGINS" ~/yumgo/backend/.env
grep -c "ExecStart.*--workers" /etc/systemd/system/yumgo-api.service   # should be 0 (single worker)
```

**Most probable root cause given "worked, then broke after days":** session/cookie
expiry over the tunnel (suspect #2) or a reconnect storm hitting the rate limiter
(suspect #3). Wallet addresses not showing is the tell that it's the socket-fed
state, not a wallet-data problem — but also verify a wallet is still **active** for
the escrow's currency (`python -m app.cli set-wallet ...` / Admin → Wallet settings),
since a deactivated wallet also hides the address.

---

## Note for whoever works on this

The wallet addresses in this deployment are **placeholders**, and the frontend
`.env` carries seeded "trust" figures (review count, founding year) that render as
literal public claims on `yumgo.site`. Keep those as obvious placeholders / accurate
values while the site is publicly reachable; they should not be dressed up as real
history or real custody on a live money-handling domain.
