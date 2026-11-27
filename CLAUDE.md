# Yumgo — working notes

Context for anyone (human or Claude) picking this project up. The [README](README.md)
documents *how to run it*; this file records *why it is the way it is* — the decisions,
the traps, and the bugs already paid for. Read this before changing escrow status logic,
the payment workflow, or the nginx config.

---

## What this is

A crypto escrow platform. The buyer funds an escrow, an administrator verifies the
deposit off-chain, and the administrator pays the seller out in two halves.

**There is no blockchain integration and none is intended.** Wallet addresses are
records in the `wallets` table, edited in Admin → Settings. Every payment is confirmed
by a human. Anything that looks like a missing on-chain check is not a bug.

The site presents as established — "11 years", "trusted since", customer reviews on the
homepage. That is a deliberate product requirement from the owner. All of it lives in
[frontend/src/config/site.js](frontend/src/config/site.js) and is driven by env vars;
the "11 years" is *computed* from `VITE_FOUNDED_YEAR` (default 2015) rather than
hardcoded, so it stays correct as years pass. Change the env var, not the copy.

### Design brief

Lightweight and traditional — old PayPal / eBay / Freelancer. Black, white, grey; simple
gradients; minimal animation; fast loads. **Mobile-first**, then responsive up to desktop.
One stylesheet: [frontend/src/styles/global.css](frontend/src/styles/global.css). No CSS
framework, and adding one would be a regression against the brief.

---

## Shape of the code

```
backend/app/
  routers/    HTTP + WebSocket surface. Thin: validate, delegate, serialise.
  services/   All business rules live here. Start here for behaviour questions.
  models/     SQLAlchemy 2 (Mapped/mapped_column) + enums.py (status sets)
  core/       security, sanitize, ratelimit, middleware, realtime (WS hub)
frontend/src/
  pages/      routed screens          components/  reusable UI
  hooks/      useEscrowSocket.js is the chat transport
  context/    AuthContext holds the session
deploy/       nginx.conf, systemd unit, update.sh, diagnose.sh
```

Routers must stay thin. If you find yourself writing an `if` about escrow state in a
router, it belongs in `services/escrows.py`.

---

## Decisions that look like mistakes but aren't

**`DecimalText` in [models/types.py](backend/app/models/types.py).** Crypto amounts are
stored as text, not `Numeric`. SQLAlchemy's `Numeric` degrades to a float on SQLite,
which silently corrupts amounts. Never swap this for `Numeric` or `Float`.

**Buyers cannot release funds, and cannot close an escrow.** Only an administrator can.
The buyer's single lever is declaring that they have paid. This was an explicit change
requested by the owner — it is not an oversight in `available_actions()`.

**The admin branch in `available_actions()` runs *before* the terminal-status guard.**
That ordering is load-bearing: a COMPLETED escrow is finished for the traders but must
still be closeable by an admin. Moving the guard up silently removes the Close button.

**`ensure_admin_user()` re-applies the configured password on every boot** and forces
`is_staff=True`. It is self-healing on purpose — a locked-out admin previously took three
separate causes to diagnose. But note the deliberate exception: an *empty*
`ESCROW_ADMIN_PASSWORD` must never wipe a working password. There is a test asserting
exactly that; if it fails, the test is right.

**The buyer sees the wallet address from the moment the escrow is created**, before any
seller has joined — flagged `ready_to_pay: false` with a "Do not send anything yet"
warning. Hiding it entirely reads to users as "the address is broken". `declare_payment`
is still refused before a seller joins, so the early visibility can't be used to pay into
an empty escrow.

**The seller never sees the address, in any status.** Tested.

**WebSocket rejections `accept()` before they `close()`** — see `_reject()` in
[routers/ws.py](backend/app/routers/ws.py). Closing before accepting makes the ASGI
server refuse at the HTTP layer, and the browser then reports a bare 1006 with no code,
so the client cannot distinguish "expired ticket" from "network blip" and retries
forever. Accepting first is what delivers 4401/4403/4404 to the browser.

---

## Bugs already fixed — please don't reintroduce

The production incident ("chat says Connecting… forever, and the wallet address vanished",
reported after the site had run fine for days) had four causes. All are fixed; three were
in [deploy/nginx.conf](deploy/nginx.conf):

1. **The WebSocket was proxied through a keepalive upstream.** An upgraded connection is
   hijacked for its lifetime and can never return to the pool. It works until nginx starts
   recycling — which is exactly why it broke "after some days". There is now a separate
   `upstream yumgo_ws` with **no** `keepalive` directive. Do not add one.
2. **`Connection: upgrade` was hardcoded.** Any non-upgrade request reaching `/api/ws/`
   got an upgrade header with nothing to upgrade, poisoning the pooled connection. Use the
   `map $http_upgrade $connection_upgrade` block that is now at the top of the file.
3. **CSP did not name `wss:`.** `connect-src 'self'` is not reliably treated as covering
   WebSocket schemes.
4. The client retried forever instead of surfacing the failure — `FATAL_CLOSE_CODES` and
   `giveUp()` in [useEscrowSocket.js](frontend/src/hooks/useEscrowSocket.js) now stop on
   4401/4403/4404 and render "Chat unavailable" with a Reload button.

Also worth knowing:

- **Sanitisation must be applied in the WebSocket path too.** `post_text` bypasses Pydantic
  entirely, so schema-level validation alone leaves a hole. `test_security.py` guards this.
- **`clean_line` turns whitespace control characters into a space**, not into nothing —
  otherwise `"one\ntwo"` became `"onetwo"`.
- **Read markers need `db.flush()`** before `last_read_at` is set, or the column default is
  evaluated before the system message exists and the marker lands in the wrong place.
- The public member count **excludes the escrow-admin account**, so a two-party escrow
  reports two members, not three.

---

## Conventions

- Comments explain *why*, never *what*. Several existing comments record a failure mode —
  keep that style; they are the reason the bugs above stay fixed.
- Every behavioural change needs a test. Backend `pytest`, frontend `vitest`.
- Suite is currently **208 backend + 27 frontend, all passing**. The backend suite takes
  ~6 minutes (bcrypt rounds); run it in the background rather than under a short timeout.
- Verify claims empirically before reporting them. Past sessions caught real bugs by
  driving headless Chrome over CDP to measure mobile layout overflow, rather than eyeballing
  the CSS.

### Local gotchas

- `cd` does not persist between shell calls — use absolute paths for `.venv`.
- An orphaned uvicorn holding port 8000 against a deleted database produces mystery 500s.
  Find it with `ss -tlnp | grep -oP 'pid=\K[0-9]+'`. Do **not** use `pkill -f` — it has
  matched and killed the agent's own shell.

---



`update.sh` preserves the live `server_name` and certificate paths when it installs the
new nginx config, so the domain is not clobbered on redeploy.

`diagnose.sh` is the first thing to run on any production report. It checks services,
loopback health, the three nginx WebSocket requirements, a live handshake through nginx,
every wallet's active/blank/placeholder state, and the `.env` production flags.

**Caveat:** the nginx changes were verified by reading and against nginx documentation —
nginx is not installed in the dev environment, so they have not been executed here.
`update.sh` runs `nginx -t` before reloading, so a mistake cannot take the site down.

---

## Open questions for the owner

1. **Close vs. Cancel.** An admin currently has two distinct actions — "Close escrow" and
   "Cancel and refund". They may be intended as one. Not changed without a decision.
2. **`backend/.env` still has `ESCROW_ADMIN_PASSWORD=admin123`.** Fine for local
   development, but it is under the 12-character minimum enforced when `APP_ENV=production`,
   so a production boot with that value **refuses to start**. The default in
   [config.py](backend/app/config.py) and `.env.production.example` are both already safe;
   only the local dev file carries the short password.
