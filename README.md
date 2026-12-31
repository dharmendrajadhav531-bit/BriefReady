# BriefReady

**BriefReady** is a website discovery, customization, requirement clarification, and freelancer quotation platform built for the **CodeOfDuty Hackathon (Round 2)**.

It helps clients turn rough website ideas into structured, quote-ready briefs and helps freelancers showcase designs at their own prices, review clearer incoming requests, and manage versioned quotations in one application.

---

## The Problem

Freelance website projects frequently stall before work even begins:

- Clients often describe what they need in vague terms (for example, *"a modern site for my clothing business"*) without specifying pages, checkout scope, content readiness, budget, or timeline.
- Freelancers receive incomplete inquiries and spend unbilled time asking repetitive clarification questions before they can quote accurately.
- Pricing and revisions are often scattered across informal messages, making it hard to track what was agreed or which quotation version is current.

## Solution & User Workflow

BriefReady structures the pre-project phase into a clear, database-backed workflow:

1. **Discover** — Clients browse published website designs, filter by category, keyword, skill, technology, or maximum budget, and inspect included pages, features, technologies, and freelancer profiles.
2. **Customize or Start Fresh** — Clients either select a design to customize (`/designs/<id>/customize`) or describe a website idea from scratch (`/clarify`).
3. **Clarify Requirements** — The backend analyzer in `services/ai_service.py` separates explicitly stated requirements from ambiguous wording, flags undecided details as **`To be confirmed`**, builds a deliverables checklist, generates targeted clarification questions, and produces an editable plain-text brief.
4. **Save & Review** — Customization requests are saved to SQLite with a read-only snapshot of the freelancer's base price. Assigned freelancers review the original request, structured analysis, and edited brief, then update the request status.
5. **Quote & Decide** — Freelancers submit or revise quotations (keeping full version history). Clients compare received quotations side by side and accept or decline the latest pending version.

---

## User Roles

| Role | Capabilities |
| --- | --- |
| **Client** | Register and log in, browse and filter designs, inspect freelancer profiles and prices, run requirement clarification, save customization requests with edited briefs, view request history, compare quotations, and accept or decline the latest pending quote. |
| **Freelancer** | Register and log in, edit their own profile (with completion tracking), upload and manage website designs with real preview images, control base pricing and publish/unpublish status, delete listings, review incoming customization requests for their own designs, update request status, and submit or revise versioned quotations. |

---

## Implemented Features

### Completed
- **Authentication & role workspaces** (`/register`, `/login`, `POST /logout`, `/client/dashboard`, `/freelancer/dashboard`) backed by SQLite.
- **Requirement clarification engine** (`/clarify`, `POST /api/ai/clarify`, `GET /api/ai/status`) with loading/error states, brief-input guidance, editable brief, edit/restore tracking, copy-to-clipboard (with fallback), and reset.
- **Website design discovery** (`/explore`, `/designs/<id>`, `GET /api/designs`, `GET /api/designs/<id>`) with search (title, summary, category, freelancer name, skills, technologies), category filters, max-price filter, and sorting. Includes 6 clearly labeled **`Demo Data`** sample designs and 3 non-loginable demo freelancer profiles seeded idempotently when `ENABLE_DEMO_SEED=1`.
- **Design customization requests** (`/designs/<id>/customize`, `POST /api/designs/<id>/analyze-customization`, `POST /api/designs/<id>/customize`, `/customization-requests/<id>`, `GET /api/customization-requests`) with structured analysis, editable brief, copy, and SQLite persistence.
- **Freelancer profile management** (`/freelancer/profile`) supporting headline, biography, skills, technologies, experience summary, portfolio URL & summary, optional starting price, currency (`USD`, `INR`, `EUR`, `GBP`), availability (`open`, `limited`, `booked`), and completion percentage.
- **Freelancer design CRUD & image uploads** (`/freelancer/designs`, `/freelancer/designs/new`, `/freelancer/designs/<id>/edit`, `POST .../toggle-publish`, `POST .../delete`, `GET /api/freelancer/designs`) with validated uploads served safely via `/uploads/designs/<filename>`.
- **Incoming request review & status workflow** (`/freelancer/requests`, `/freelancer/requests/<id>`, `POST .../status`, `GET /api/freelancer/requests`) supporting `Received`, `Reviewing`, `Clarification Needed`, `Quoted`, and `Accepted`.
- **Versioned quotation management** (`POST /freelancer/requests/<id>/quote`, `/freelancer/quotations`, `/client/quotations`, `POST /client/quotations/<id>/respond`, `GET /api/quotations/<id>`, `POST /api/freelancer/requests/<id>/quote`, `POST /api/client/quotations/<id>/respond`) preserving earlier versions as `superseded` on revision and locking accepted agreements.
- **Responsive light & dark UI** persisted in `localStorage`, mobile navigation drawer, password visibility toggles, and delete confirmation dialogs.

### Planned (Not Yet Implemented)
- **Client–freelancer messaging** (`/messages/` currently returns a `"planned"` JSON status response; the SQLite `messages` table exists).
- **Standalone project tracking** (`/projects/` currently returns a `"planned"` JSON status response; the SQLite `projects` and legacy `quotations` tables exist).
- **External LLM provider adapters** (OpenAI, Gemini, or Anthropic integration behind server-side environment variables).
- **Automated CI test suite** (verification scripts were run locally against isolated temporary databases; no committed `tests/` directory is included yet).

---

## Local Rule-Based AI Clarification Engine (Honest Disclosure)

BriefReady **does not currently connect to any external LLM or paid AI API**. Both `/clarify` and `/designs/<id>/customize` run a deterministic, local Python rule-based engine inside `services/ai_service.py` (`engine: "rule_based_local"`, `llm_connected: false`).

How it works:
- Uses curated regular-expression pattern dictionaries for business type, design style, pages, features, integrations, target audience, content readiness, budget, and timeline.
- Checks for explicit negation phrases (such as *"haven't decided my budget or how many pages I need"*) so undecided items are never misclassified as confirmed.
- Flags subjective or ambiguous wording (such as *"modern"*, *"browse products"* without checkout details, or *"contact me"* without specifying a channel) under **Unclear Requirements**.
- Labels every unspecified detail as **`To be confirmed`** rather than inventing scope, pricing, or payment gateways.
- Returns seven structured sections: **A.** Original Request (verbatim), **B.** Confirmed Requirements (with matched `source_phrase`), **C.** Unclear Requirements, **D.** Missing Decisions, **E.** Deliverables Checklist, **F.** Clarification Questions (with rationale), and **G.** Editable Structured Project Brief.
- Detects very short inputs (`< 6` words or `< 25` characters) and provides guidance on what information is missing.

`GET /api/ai/status` exposes this status transparently at runtime, and UI badges explicitly display **Local Rule-Based Engine · No LLM Connected**.

---

## Technology Stack

- **Python** — Application logic, validation, and rule-based requirement analysis
- **Flask** — App factory, modular blueprints, Jinja2 templating, sessions, and JSON APIs
- **SQLite** — Persistent relational storage (`WAL` mode, foreign keys, busy timeout, additive startup migrations)
- **HTML** — Semantic, accessible Jinja2 templates
- **CSS** — Responsive design system (Navy `#102B63`, Royal Blue `#1769E0`, Purple `#6941C6`, Light Blue `#EAF2FF`) with light/dark themes
- **JavaScript** — Vanilla JS for theme toggle, mobile nav, password toggles, delete confirmation, brief analysis/editing, and clipboard copy (shared `window.BriefReadyUI` helpers in `static/js/main.js`)
- **WSGI & Config** — `python-dotenv`, `gunicorn` (non-Windows via `requirements.txt` marker), `waitress` (Windows via `requirements.txt` marker)

---

## Project Structure

```text
BriefReady/
├── app.py                              # Flask app factory, security headers, error handlers, upload route
├── wsgi.py                             # Production WSGI entry point (exports `app`)
├── config.py                           # Development, Testing, and Production configs
├── Procfile                            # Gunicorn start command (1 worker / 4 threads for SQLite)
├── requirements.txt                    # Python dependencies
├── .env.example                        # Safe environment variable placeholders
├── .gitignore                          # Excludes .env, venvs, SQLite DBs, and user uploads
├── database/
│   ├── __init__.py
│   └── db.py                           # Schema, additive migrations, and demo seed data
├── models/
│   ├── __init__.py
│   ├── user.py                         # Users, freelancer profiles, completion calculation
│   ├── design.py                       # Catalog filtering and owner-scoped design CRUD
│   ├── customization.py                # Customization request persistence & status updates
│   ├── quotation.py                    # Versioned quotations & client accept/decline logic
│   └── project.py                      # Dashboard count aggregations
├── routes/
│   ├── __init__.py
│   ├── auth.py                         # Register, login, logout, CSRF & role decorators
│   ├── clarify.py                      # /clarify page and POST /api/ai/clarify
│   ├── client.py                       # Client dashboard, catalog, customize, quotations & APIs
│   ├── freelancer.py                   # Freelancer dashboard, profile, designs, requests, quotes & APIs
│   ├── messages.py                     # Planned messaging module status endpoint
│   └── projects.py                     # Planned projects module status endpoint
├── services/
│   ├── __init__.py
│   ├── ai_service.py                   # Local rule-based requirement & customization analyzer
│   └── uploads.py                      # Image validation, safe storage, and cleanup
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── error.html
│   ├── clarify.html
│   ├── explore_designs.html
│   ├── design_detail.html
│   ├── customize_design.html
│   ├── customization_saved.html
│   ├── client_dashboard.html
│   ├── client_quotations.html
│   ├── freelancer_dashboard.html
│   ├── freelancer_profile.html
│   ├── freelancer_designs.html
│   ├── freelancer_design_form.html
│   ├── freelancer_requests.html
│   ├── freelancer_request_detail.html
│   └── freelancer_quotations.html
└── static/
    ├── css/
    │   └── style.css
    ├── js/
    │   ├── main.js
    │   ├── clarify.js
    │   └── customize.js
    ├── images/
    │   ├── briefready-mark.svg
    │   └── designs/                    # Offline demo SVG website previews (6 files)
    │       ├── agency-orbit.svg
    │       ├── business-nova.svg
    │       ├── ecommerce-thread.svg
    │       ├── portfolio-lens.svg
    │       ├── restaurant-ember.svg
    │       └── saas-pulse.svg
    └── uploads/
        └── designs/
            └── .gitkeep                # Runtime folder for uploaded design images
```

---

## Local Installation & Run Instructions (Windows PowerShell)

```powershell
cd "C:\Users\dharm\OneDrive\Desktop\BriefReady"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a persistent `SECRET_KEY` and paste it into `.env`:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Start the development server:

```powershell
python app.py
```

Open `http://127.0.0.1:5000`.

Optional database initialization CLI (schema and additive migrations also run automatically on app startup):

```powershell
flask --app app init-db
```

### Production WSGI Commands

- **Windows (Waitress):** `.\.venv\Scripts\waitress-serve.exe --listen=0.0.0.0:5000 wsgi:app`
- **Linux / PaaS (Gunicorn, matches `Procfile`):** `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60`

---

## Environment Variables

Copy `.env.example` to `.env`. Never commit `.env` or real secrets.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | *(required in prod)* | Signs session cookies and CSRF tokens. Production mode raises `RuntimeError` if missing, a placeholder, or shorter than 16 characters. |
| `FLASK_ENV` | `development` | `development`, `testing`, or `production`. |
| `FLASK_DEBUG` | `1` (dev) / `0` (prod) | Toggles Flask debug mode. |
| `HOST` | `127.0.0.1` | Bind host for `python app.py`. |
| `PORT` | `5000` | Port for `python app.py`. |
| `SESSION_COOKIE_SECURE` | Blank (`0` dev / `1` prod) | Restricts session cookies to HTTPS. Leave blank locally to auto-default safely. |
| `TRUST_PROXY_HEADERS` | `0` | Set `1` only behind a trusted reverse proxy to enable Werkzeug `ProxyFix`. |
| `DATABASE_PATH` | `database/briefready.db` | SQLite file path (relative to project root or absolute persistent-disk path). |
| `UPLOAD_FOLDER` | `static/uploads/designs` | Directory for uploaded preview images (relative or absolute). |
| `ENABLE_DEMO_SEED` | `1` | Seeds 3 demo freelancer records and 6 sample designs when absent. Set `0` to disable. |
| `AI_PROVIDER` / `AI_API_KEY` / `AI_MODEL` / `AI_TIMEOUT_SECONDS` | Blank / `30` | Reserved server-side configuration for optional future LLM integration. |

---

## Application Routes

### Public Pages & APIs
| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/` | Landing page |
| `GET` | `/clarify` | Local rule-based requirement clarification page |
| `POST` | `/api/ai/clarify` | Analyzes a raw website idea and returns structured sections A–G JSON |
| `GET` | `/api/ai/status` | Reports honest AI engine configuration status |
| `GET` | `/explore` | Searchable, filterable website design catalog |
| `GET` | `/designs/<id>` | Design details, included pages/features, tech, and freelancer profile |
| `GET` | `/designs/<id>/customize` | Customization request form and analyzer |
| `GET` | `/api/designs` | Filtered published designs JSON (`q`, `category`, `max_price`, `sort`) |
| `GET` | `/api/designs/<id>` | Single published design detail JSON |
| `POST` | `/api/designs/<id>/analyze-customization` | Runs rule-based customization analysis |
| `POST` | `/api/designs/<id>/customize` | Validates and saves a customization request (server-locked base price) |
| `GET` | `/uploads/designs/<filename>` | Serves validated uploaded preview images from `UPLOAD_FOLDER` |
| `GET` | `/api/health` | Database health and runtime status JSON |

### Authentication
| Method | Route | Purpose |
| --- | --- | --- |
| `GET, POST` | `/register` | Account registration with role selection (`?role=client` or `?role=freelancer`) |
| `GET, POST` | `/login` | Sign in with safe relative `next` redirects |
| `POST` | `/logout` | CSRF-protected sign out |

### Client Routes
| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/client/dashboard` | Client metrics, saved requests, and module status |
| `GET` | `/client/quotations` | Side-by-side quotation comparison and version history |
| `POST` | `/client/quotations/<id>/respond` | Accept or decline the latest pending quotation |
| `GET` | `/customization-requests/<id>` | Saved request & quotation view (owner-restricted when tied to an account) |
| `GET` | `/api/customization-requests` | Authenticated list of requests for the current client or freelancer |
| `GET` | `/api/quotations/<id>` | Single quotation JSON (owning client or assigned freelancer only) |
| `POST` | `/api/client/quotations/<id>/respond` | JSON accept/decline endpoint for the owning client |

### Freelancer Routes
| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/freelancer/dashboard` | Metrics, profile completion bar, quick actions, recent designs & requests |
| `GET, POST` | `/freelancer/profile` | Edit own freelancer profile |
| `GET` | `/freelancer/designs` | Manage own published and draft designs |
| `GET, POST` | `/freelancer/designs/new` | Upload a new website design and preview image |
| `GET, POST` | `/freelancer/designs/<id>/edit` | Edit own design listing, price, or preview image |
| `POST` | `/freelancer/designs/<id>/toggle-publish` | Publish or unpublish own listing |
| `POST` | `/freelancer/designs/<id>/delete` | Delete own listing and remove its uploaded preview file |
| `GET` | `/freelancer/requests` | Incoming customization requests (with status filter) |
| `GET` | `/freelancer/requests/<id>` | Review original request, analysis, edited brief, and quote history |
| `POST` | `/freelancer/requests/<id>/status` | Update request workflow status |
| `POST` | `/freelancer/requests/<id>/quote` | Submit a new quotation or revised version |
| `GET` | `/freelancer/quotations` | List all submitted quotation versions |
| `GET` | `/api/freelancer/designs` | Authenticated freelancer's own designs JSON |
| `GET` | `/api/freelancer/requests` | Authenticated freelancer's incoming requests JSON |
| `POST` | `/api/freelancer/requests/<id>/quote` | Submit or revise a quotation via JSON API |

### Planned Module Endpoints
- `GET /projects/` — Authenticated JSON endpoint returning `status: "planned"`
- `GET /messages/` — Authenticated JSON endpoint returning `status: "planned"`

---

## Implemented Security Measures

- **Password hashing**: Passwords are stored using Werkzeug's `generate_password_hash` and verified with `check_password_hash`. Demo freelancer accounts are seeded with random unguessable hashes.
- **Session security**: `HttpOnly` and `SameSite=Lax` cookies, `SESSION_COOKIE_SECURE` defaulting to `True` in production, session clearing on login/register/logout, and mandatory non-placeholder `SECRET_KEY` in `ProductionConfig`.
- **CSRF protection**: Session-bound tokens validated with constant-time `hmac.compare_digest` on HTML state-changing forms (auth, logout, profile edit, design create/edit/toggle/delete, status updates, quotations, and client quote responses).
- **Role-based access & ownership checks**: `@role_required` and explicit server-side owner checks prevent users from viewing, editing, toggling, deleting, quoting, or responding to another user's records.
- **Server-controlled pricing integrity**: `customization_requests.design_base_price_snapshot` is always copied from the authoritative `designs` row in SQLite; any client-submitted price fields are ignored. Accepted quotations cannot be overwritten.
- **Secure file uploads**: Extension allowlist (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`), MIME prefix check, magic-byte signature verification, 5 MB `MAX_CONTENT_LENGTH` limit (handled with HTTP `413`), UUID filenames, and resolved-path traversal checks on save, serve, and delete.
- **SQL & XSS hardening**: Parameterized SQLite queries across all models, Jinja2 auto-escaping, safe DOM creation via `textContent` in JS, `http`/`https` validation on user-provided URLs, and relative-only `next` redirect checks.
- **HTTP headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.

---

## Future Improvements

1. **Client–freelancer messaging**: Build threaded per-request chat using the existing `messages` table.
2. **Real LLM integration**: Add optional server-side provider adapters (OpenAI, Gemini, or Anthropic) in `services/ai_service.py` while keeping the local rule engine as a transparent fallback when unconfigured.
3. **Standalone project tracking**: Expand `/projects/` for milestone tracking after a quotation is accepted.
4. **Automated test suite & CI**: Move verification checks into a permanent `pytest` suite and run them automatically in GitHub Actions.
5. **Production scaling**: Migrate from SQLite + local disk uploads to managed PostgreSQL and object storage (e.g., S3/R2) for multi-instance deployment.
6. **Guest request linking & CSRF on JSON APIs**: Allow anonymous customization requests saved before signup to be claimed after login, and add CSRF header enforcement for cookie-authenticated JSON mutation endpoints.
