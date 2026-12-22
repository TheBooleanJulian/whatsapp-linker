<p align="center"><img src=".github/assets/hero.png" alt="WaLink: WhatsApp link shortener with custom pre-filled messages" width="100%"></p>

<div align="center">

# WaLink

**A self-hosted wa.link clone — shortened, editable WhatsApp click-to-chat links with click tracking.**

![Python](https://img.shields.io/badge/-Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/-FastAPI-009688?logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/license-AGPLv3%20%2B%20Commercial-00D4C8.svg)

</div>

---

## What it does

WaLink creates shortened WhatsApp click-to-chat links with a custom, editable message and click tracking, built with FastAPI + SQLite. Instead of hardcoding a `wa.me` link with a fixed message into every CTA button on a site, you point buttons at a stable short URL (`/r/{code}`) and can change the underlying phone number or message at any time without touching the website code.

## Features

- Create a link from a WhatsApp number + custom message (supports emoji and line breaks)
- Editable message/phone number after creation — the short URL never changes, so existing embedded CTA buttons automatically pick up the new message
- Every visit to the short URL is logged and counted before redirecting to WhatsApp, with the 20 most recent click timestamps available per link
- One-click "Copy embed" gives a ready `<a>` tag to drop into any page's CTA button
- Per-user auth (email + password) — links are scoped to their owner, but the `code` namespace is global site-wide (like bit.ly)
- Public, unauthenticated redirects at `/r/{code}` — visitors never see a login screen
- Passwords hashed with PBKDF2-HMAC-SHA256 (stdlib `hashlib`, no C-extension dependency)
- Signed, `HttpOnly`, `SameSite=Lax` session cookies (via `itsdangerous`), valid for 30 days, with no server-side session table

## Tech Stack

| Layer | Choice |
|---|---|
| Language | Python |
| Backend | FastAPI + Uvicorn |
| Validation | Pydantic, email-validator |
| Sessions | Signed cookies via itsdangerous |
| Database | SQLite |
| Frontend | Plain HTML/CSS/JS (`index.html`, `app.js`, `style.css`) |
| Deployment | Zeabur (`zbpack.json`) |

## Screenshots

Shown with demo links and numbers.

![Link list with click counts and copy, edit and delete buttons](docs/screenshots/links.png)

## Quick Start

```bash
pip install -r requirements.txt --break-system-packages
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000` for the dashboard.

### Important: set a secret key in production

**You must set `WALINK_SECRET_KEY`** before deploying for real use. Without it, the app falls back to a hardcoded dev key, which means anyone could forge a session cookie.

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### Deploying (Zeabur)

1. Push this folder to a GitHub repo.
2. Connect the repo in Zeabur — `zbpack.json` is already set up.
3. Add a persistent volume mounted at `/data` so users, links, and click history survive redeploys.
4. Set environment variables:
   - `WALINK_SECRET_KEY` — required, see above.
   - `WALINK_BASE_URL` — e.g. `https://link.example.com`, used to build the `short_url` field returned by the API and shown in the dashboard. Without it, links default to `http://localhost:8000/r/...`.
5. Point a domain/subdomain at the Zeabur service and serve it over HTTPS — session cookies are marked `Secure` automatically whenever the request comes in over `https`.

### Embedding in CTA buttons

```html
<a href="https://link.example.com/r/weddings" target="_blank" rel="noopener" class="cta-whatsapp">
  Chat on WhatsApp
</a>
```

The "Copy embed" button on each link card gives this exact snippet pre-filled.

### API reference

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/links` | Create a link |
| GET | `/api/links` | List all links |
| GET | `/api/links/{code}` | Get one link |
| PUT | `/api/links/{code}` | Edit phone / message / label |
| DELETE | `/api/links/{code}` | Delete a link |
| GET | `/api/links/{code}/stats` | Link details + recent click timestamps |
| GET | `/r/{code}` | Public redirect (tracks the click) |

`POST /api/links` body:

```json
{
  "phone": "6598566543",
  "message": "Hi! I'm keen to book...",
  "label": "Homepage hero CTA",
  "custom_code": "weddings"
}
```

`custom_code` is optional — omit it for a random 6-character code.

## Status / Roadmap

- [x] Link creation, editing, and deletion with custom or random codes
- [x] Click tracking with recent-click timestamps per link
- [x] Per-user auth with scoped link ownership
- [x] Copy-embed snippet generation
- [ ] Rate limiting on `/api/auth/login` and `/api/auth/signup`
- [ ] Email verification / password reset flow
- [ ] Plans, limits, or billing tiers per account

## Changelog

- **2026-07-31** — Initial release: FastAPI + SQLite click-to-chat link shortener with per-user auth, click tracking, and embeddable CTA snippets.

<!-- tbj:license:start · managed by tbj-brand — edits inside are overwritten -->
## License

This project is dual licensed.

- **Community Edition** — [GNU Affero General Public License v3 (AGPLv3)](LICENSE). Free to use, modify, and self-host. If you distribute a modified version or run it as a network service, you must make the corresponding source available.
- **Commercial License** — for organisations that want to embed, modify, or distribute this software without AGPLv3's obligations. See [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md).
<!-- tbj:license:end -->

---

<div align="center">
<sub>Built by <a href="https://github.com/TheBooleanJulian">@TheBooleanJulian</a></sub>
</div>
