"""SQLite database connection management, migrations, and demo seeding."""

from __future__ import annotations

import json
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, current_app, g
from werkzeug.security import generate_password_hash

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('client', 'freelancer')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS freelancer_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    headline TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    skills TEXT NOT NULL DEFAULT '',
    technologies TEXT NOT NULL DEFAULT '',
    experience TEXT NOT NULL DEFAULT '',
    portfolio_url TEXT NOT NULL DEFAULT '',
    portfolio_summary TEXT NOT NULL DEFAULT '',
    starting_price REAL CHECK (starting_price IS NULL OR starting_price >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    availability TEXT NOT NULL DEFAULT 'open' CHECK (availability IN ('open', 'limited', 'booked')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS designs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    freelancer_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    included_pages TEXT NOT NULL DEFAULT '[]',
    features TEXT NOT NULL DEFAULT '[]',
    technologies TEXT NOT NULL DEFAULT '[]',
    preview_image TEXT NOT NULL DEFAULT '',
    demo_url TEXT NOT NULL DEFAULT '',
    base_price REAL NOT NULL CHECK (base_price >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    delivery_days INTEGER NOT NULL DEFAULT 14 CHECK (delivery_days > 0),
    is_published INTEGER NOT NULL DEFAULT 0 CHECK (is_published IN (0, 1)),
    is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS customization_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    design_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    client_id INTEGER,
    design_base_price_snapshot REAL NOT NULL CHECK (design_base_price_snapshot >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    color_changes TEXT NOT NULL DEFAULT '',
    font_preferences TEXT NOT NULL DEFAULT '',
    layout_changes TEXT NOT NULL DEFAULT '',
    pages_changes TEXT NOT NULL DEFAULT '',
    features_to_add TEXT NOT NULL DEFAULT '',
    content_changes TEXT NOT NULL DEFAULT '',
    reference_url TEXT NOT NULL DEFAULT '',
    additional_instructions TEXT NOT NULL DEFAULT '',
    combined_request TEXT NOT NULL DEFAULT '',
    analysis_json TEXT,
    structured_brief TEXT,
    status TEXT NOT NULL DEFAULT 'received'
        CHECK (status IN (
            'draft', 'submitted', 'received', 'in_review', 'reviewing',
            'clarification_needed', 'quoted', 'accepted', 'declined', 'archived'
        )),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS customization_quotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customization_request_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    version_number INTEGER NOT NULL DEFAULT 1 CHECK (version_number >= 1),
    is_latest INTEGER NOT NULL DEFAULT 1 CHECK (is_latest IN (0, 1)),
    price REAL NOT NULL CHECK (price >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    delivery_days INTEGER NOT NULL CHECK (delivery_days > 0),
    work_scope TEXT NOT NULL,
    included_deliverables TEXT NOT NULL DEFAULT '',
    exclusions TEXT NOT NULL DEFAULT '',
    additional_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'superseded')),
    client_response_note TEXT NOT NULL DEFAULT '',
    responded_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL,
    freelancer_id INTEGER,
    design_id INTEGER,
    title TEXT NOT NULL,
    raw_idea TEXT NOT NULL DEFAULT '',
    structured_brief TEXT,
    budget_min REAL CHECK (budget_min IS NULL OR budget_min >= 0),
    budget_max REAL CHECK (budget_max IS NULL OR budget_max >= 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'in_review', 'quoted', 'active', 'completed', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS quotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    timeline_days INTEGER NOT NULL CHECK (timeline_days > 0),
    scope_summary TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'withdrawn')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_designs_published_category
    ON designs (is_published, category, base_price);
CREATE INDEX IF NOT EXISTS idx_designs_freelancer
    ON designs (freelancer_id);
CREATE INDEX IF NOT EXISTS idx_customizations_design
    ON customization_requests (design_id, created_at);
CREATE INDEX IF NOT EXISTS idx_customizations_client
    ON customization_requests (client_id, created_at);
CREATE INDEX IF NOT EXISTS idx_customizations_freelancer
    ON customization_requests (freelancer_id, status);
CREATE INDEX IF NOT EXISTS idx_custom_quotes_request
    ON customization_quotations (customization_request_id, version_number);
CREATE INDEX IF NOT EXISTS idx_custom_quotes_freelancer
    ON customization_quotations (freelancer_id, status);
CREATE INDEX IF NOT EXISTS idx_projects_client
    ON projects (client_id, status);
CREATE INDEX IF NOT EXISTS idx_projects_freelancer
    ON projects (freelancer_id, status);
CREATE INDEX IF NOT EXISTS idx_quotations_project
    ON quotations (project_id);
CREATE INDEX IF NOT EXISTS idx_messages_project_created
    ON messages (project_id, created_at);
"""

# Safe additive column migrations for existing Stage 1/2/3 SQLite databases
DESIGN_COLUMN_MIGRATIONS: list[tuple[str, str]] = [
    ("description", "TEXT NOT NULL DEFAULT ''"),
    ("included_pages", "TEXT NOT NULL DEFAULT '[]'"),
    ("features", "TEXT NOT NULL DEFAULT '[]'"),
    ("technologies", "TEXT NOT NULL DEFAULT '[]'"),
    ("is_demo", "INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))"),
]

FREELANCER_PROFILE_MIGRATIONS: list[tuple[str, str]] = [
    ("technologies", "TEXT NOT NULL DEFAULT ''"),
    ("experience", "TEXT NOT NULL DEFAULT ''"),
    ("portfolio_url", "TEXT NOT NULL DEFAULT ''"),
    ("portfolio_summary", "TEXT NOT NULL DEFAULT ''"),
]

DEMO_FREELANCERS = [
    {
        "full_name": "Aarav Kulkarni (Demo)",
        "email": "aarav.kulkarni@demo.briefready.local",
        "headline": "Sample Business & SaaS Frontend Developer — Demo Profile",
        "bio": "Clearly labeled demo freelancer profile used to showcase the BriefReady Stage 3 design discovery experience. Not a real user account.",
        "skills": "HTML, CSS, JavaScript, Responsive UI, Corporate Websites, SEO",
        "technologies": "HTML5, CSS3, JavaScript, Flask, SQLite",
        "experience": "Sample demo profile (illustrative only)",
        "portfolio_url": "",
        "portfolio_summary": "Demo profile for browsing showcase layouts.",
        "starting_price": 650.0,
        "currency": "USD",
        "availability": "open",
    },
    {
        "full_name": "Maya Nair (Demo)",
        "email": "maya.nair@demo.briefready.local",
        "headline": "Sample UI Designer & Portfolio Specialist — Demo Profile",
        "bio": "Clearly labeled demo freelancer profile illustrating portfolio and creative studio designs in BriefReady. Not a real user account.",
        "skills": "UI/UX Design, CSS Grid, Typography, Interactive Galleries, Figma",
        "technologies": "Figma, CSS Grid, SVG, Vanilla JS",
        "experience": "Sample demo profile (illustrative only)",
        "portfolio_url": "",
        "portfolio_summary": "Demo profile for portfolio and agency layouts.",
        "starting_price": 500.0,
        "currency": "USD",
        "availability": "open",
    },
    {
        "full_name": "Rohan Deshmukh (Demo)",
        "email": "rohan.deshmukh@demo.briefready.local",
        "headline": "Sample E-Commerce & Hospitality Builder — Demo Profile",
        "bio": "Clearly labeled demo freelancer profile demonstrating storefront and restaurant catalog layouts. Not a real user account.",
        "skills": "E-commerce UI, Python Flask, Catalog Systems, Mobile Optimization",
        "technologies": "Python, Flask, Jinja2, CSS3, JavaScript",
        "experience": "Sample demo profile (illustrative only)",
        "portfolio_url": "",
        "portfolio_summary": "Demo profile for storefront and hospitality designs.",
        "starting_price": 800.0,
        "currency": "USD",
        "availability": "limited",
    },
]

DEMO_DESIGNS = [
    {
        "freelancer_email": "aarav.kulkarni@demo.briefready.local",
        "title": "Nova Consulting Corporate",
        "slug": "demo-nova-consulting-corporate",
        "category": "Business",
        "summary": "Structured corporate website layout with executive hero metrics, service cards, and lead inquiry flow.",
        "description": (
            "Demo template designed for consulting firms, B2B advisors, and service businesses seeking a "
            "trustworthy corporate presence. Includes clean visual hierarchy, service breakdowns, metrics "
            "highlights, and a responsive inquiry section ready for customization."
        ),
        "included_pages": ["Home", "About Us", "Services", "Case Highlights", "Contact"],
        "features": [
            "Responsive navigation and hero KPI preview",
            "Modular 3-column service overview cards",
            "Client trust bar and testimonial block",
            "Accessible contact and inquiry layout",
        ],
        "technologies": ["HTML5", "CSS3", "JavaScript", "Responsive Grid"],
        "preview_image": "images/designs/business-nova.svg",
        "base_price": 750.0,
        "currency": "USD",
        "delivery_days": 10,
    },
    {
        "freelancer_email": "maya.nair@demo.briefready.local",
        "title": "Frame & Light Studio",
        "slug": "demo-frame-light-studio",
        "category": "Portfolio",
        "summary": "Editorial minimalist portfolio with asymmetric gallery grid designed for photographers and creators.",
        "description": (
            "Demo editorial layout tailored for photographers, designers, architects, and independent creatives. "
            "Balances generous whitespace with a bold masonry showcase so visual work remains the centerpiece "
            "across desktop, tablet, and mobile screens."
        ),
        "included_pages": ["Home", "Selected Work", "About", "Contact"],
        "features": [
            "Asymmetric gallery showcase grid",
            "Project highlight cards with concise captions",
            "Editorial typography system",
            "Direct inquiry call-to-action strip",
        ],
        "technologies": ["HTML5", "CSS3", "Vanilla JS", "SVG Graphics"],
        "preview_image": "images/designs/portfolio-lens.svg",
        "base_price": 520.0,
        "currency": "USD",
        "delivery_days": 7,
    },
    {
        "freelancer_email": "rohan.deshmukh@demo.briefready.local",
        "title": "Threadline Apparel Storefront",
        "slug": "demo-threadline-apparel-storefront",
        "category": "E-commerce",
        "summary": "Modern apparel storefront featuring announcement bar, seasonal hero banner, and clean product grid.",
        "description": (
            "Demo storefront layout crafted for clothing labels, boutiques, and independent product brands. "
            "Designed to showcase collections clearly—ready to be customized as either a browsing catalog "
            "or extended into a full checkout store once scope is confirmed."
        ),
        "included_pages": ["Home", "Shop / Catalog", "Collection Highlights", "About", "Contact"],
        "features": [
            "Top announcement banner and category nav",
            "4-column responsive product card grid",
            "Featured seasonal campaign hero section",
            "Clear pricing & CTA placement per item",
        ],
        "technologies": ["HTML5", "CSS3", "JavaScript", "Flask-Ready Templates"],
        "preview_image": "images/designs/ecommerce-thread.svg",
        "base_price": 1150.0,
        "currency": "USD",
        "delivery_days": 16,
    },
    {
        "freelancer_email": "rohan.deshmukh@demo.briefready.local",
        "title": "Ember & Olive Bistro",
        "slug": "demo-ember-olive-bistro",
        "category": "Restaurant",
        "summary": "Warm hospitality layout pairing atmospheric hero branding with structured menu lists and reservation panel.",
        "description": (
            "Demo website concept built for restaurants, cafes, bakeries, and bistros. Highlights signature "
            "dishes, legible price menus, and a dedicated table-inquiry panel that adapts cleanly for mobile "
            "diners checking hours or directions on the go."
        ),
        "included_pages": ["Home", "Menu", "Our Story", "Reservations & Contact"],
        "features": [
            "Atmosphere-first full-width hero header",
            "Clean categorized menu & pricing layout",
            "Dedicated reservation inquiry card",
            "Mobile-friendly hours & location block",
        ],
        "technologies": ["HTML5", "CSS3", "JavaScript"],
        "preview_image": "images/designs/restaurant-ember.svg",
        "base_price": 680.0,
        "currency": "USD",
        "delivery_days": 9,
    },
    {
        "freelancer_email": "maya.nair@demo.briefready.local",
        "title": "Orbit Digital Launchpad",
        "slug": "demo-orbit-digital-launchpad",
        "category": "Agency",
        "summary": "High-contrast digital agency showcase with gradient hero framing and side-by-side case study cards.",
        "description": (
            "Demo design built for creative agencies, product studios, and marketing teams that want to "
            "present services and outcomes with bold navy-to-purple branding. Ready for tailored case studies, "
            "service packages, and lead-capture adjustments."
        ),
        "included_pages": ["Home", "Services", "Case Studies", "Team / About", "Start a Project"],
        "features": [
            "Bold gradient hero with geometric accents",
            "Structured case study preview cards",
            "Clear service pillar breakdown",
            "Conversion-focused project CTA footer",
        ],
        "technologies": ["HTML5", "CSS3", "JavaScript", "Modern CSS Variables"],
        "preview_image": "images/designs/agency-orbit.svg",
        "base_price": 920.0,
        "currency": "USD",
        "delivery_days": 12,
    },
    {
        "freelancer_email": "aarav.kulkarni@demo.briefready.local",
        "title": "PulseMetrics Analytics",
        "slug": "demo-pulsemetrics-analytics",
        "category": "SaaS",
        "summary": "Conversion-oriented SaaS marketing site featuring centered value prop and dark product dashboard preview.",
        "description": (
            "Demo landing and marketing site tailored for software products, B2B SaaS startups, and analytics "
            "tools. Pairs a crisp light marketing canvas with a high-contrast embedded product mockup to explain "
            "key capabilities before users sign up or request a demo."
        ),
        "included_pages": ["Home / Landing", "Features", "Pricing", "FAQ", "Contact / Demo"],
        "features": [
            "Centered SaaS headline and dual CTA buttons",
            "Embedded dark-mode dashboard preview graphic",
            "Modular feature highlight sections",
            "Pricing & FAQ layout foundations",
        ],
        "technologies": ["HTML5", "CSS3", "JavaScript", "Light/Dark Tokens"],
        "preview_image": "images/designs/saas-pulse.svg",
        "base_price": 980.0,
        "currency": "USD",
        "delivery_days": 14,
    },
]


def _migrate_table_columns(
    conn: sqlite3.Connection,
    table_name: str,
    migrations: list[tuple[str, str]],
) -> None:
    """Apply safe additive column migrations to an existing SQLite table."""
    existing_cols = {
        row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")


def _migrate_customization_status_constraint(conn: sqlite3.Connection) -> None:
    """Upgrade Stage 3 customization_requests CHECK constraint to support Stage 4 statuses."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'customization_requests'"
    ).fetchone()
    if row is None or not row["sql"]:
        return
    table_sql = str(row["sql"])
    if "clarification_needed" in table_sql and "accepted" in table_sql:
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.executescript(
            """
            CREATE TABLE customization_requests_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                design_id INTEGER NOT NULL,
                freelancer_id INTEGER NOT NULL,
                client_id INTEGER,
                design_base_price_snapshot REAL NOT NULL CHECK (design_base_price_snapshot >= 0),
                currency TEXT NOT NULL DEFAULT 'USD',
                color_changes TEXT NOT NULL DEFAULT '',
                font_preferences TEXT NOT NULL DEFAULT '',
                layout_changes TEXT NOT NULL DEFAULT '',
                pages_changes TEXT NOT NULL DEFAULT '',
                features_to_add TEXT NOT NULL DEFAULT '',
                content_changes TEXT NOT NULL DEFAULT '',
                reference_url TEXT NOT NULL DEFAULT '',
                additional_instructions TEXT NOT NULL DEFAULT '',
                combined_request TEXT NOT NULL DEFAULT '',
                analysis_json TEXT,
                structured_brief TEXT,
                status TEXT NOT NULL DEFAULT 'received'
                    CHECK (status IN (
                        'draft', 'submitted', 'received', 'in_review', 'reviewing',
                        'clarification_needed', 'quoted', 'accepted', 'declined', 'archived'
                    )),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE CASCADE,
                FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE SET NULL
            );

            INSERT INTO customization_requests_new (
                id, design_id, freelancer_id, client_id, design_base_price_snapshot,
                currency, color_changes, font_preferences, layout_changes, pages_changes,
                features_to_add, content_changes, reference_url, additional_instructions,
                combined_request, analysis_json, structured_brief, status, created_at, updated_at
            )
            SELECT
                id, design_id, freelancer_id, client_id, design_base_price_snapshot,
                currency, color_changes, font_preferences, layout_changes, pages_changes,
                features_to_add, content_changes, reference_url, additional_instructions,
                combined_request, analysis_json, structured_brief, status, created_at, updated_at
            FROM customization_requests;

            DROP TABLE customization_requests;
            ALTER TABLE customization_requests_new RENAME TO customization_requests;

            CREATE INDEX IF NOT EXISTS idx_customizations_design
                ON customization_requests (design_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_customizations_client
                ON customization_requests (client_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_customizations_freelancer
                ON customization_requests (freelancer_id, status);
            """
        )
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def seed_demo_designs(conn: sqlite3.Connection) -> None:
    """Idempotently seed clearly marked demo freelancers and sample designs."""
    freelancer_ids: dict[str, int] = {}

    for demo in DEMO_FREELANCERS:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (demo["email"],),
        ).fetchone()
        if row is None:
            unusable_hash = generate_password_hash(secrets.token_urlsafe(32))
            cursor = conn.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (?, ?, ?, 'freelancer')
                """,
                (demo["full_name"], demo["email"], unusable_hash),
            )
            user_id = int(cursor.lastrowid)
        else:
            user_id = int(row["id"])

        freelancer_ids[demo["email"]] = user_id

        conn.execute(
            """
            INSERT OR IGNORE INTO freelancer_profiles (
                user_id, headline, bio, skills, technologies, experience,
                portfolio_url, portfolio_summary, starting_price, currency, availability
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                demo["headline"],
                demo["bio"],
                demo["skills"],
                demo["technologies"],
                demo["experience"],
                demo["portfolio_url"],
                demo["portfolio_summary"],
                demo["starting_price"],
                demo["currency"],
                demo["availability"],
            ),
        )

    for design in DEMO_DESIGNS:
        freelancer_id = freelancer_ids[design["freelancer_email"]]
        conn.execute(
            """
            INSERT OR IGNORE INTO designs (
                freelancer_id, title, slug, category, summary, description,
                included_pages, features, technologies, preview_image,
                base_price, currency, delivery_days, is_published, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1)
            """,
            (
                freelancer_id,
                design["title"],
                design["slug"],
                design["category"],
                design["summary"],
                design["description"],
                json.dumps(design["included_pages"]),
                json.dumps(design["features"]),
                json.dumps(design["technologies"]),
                design["preview_image"],
                design["base_price"],
                design["currency"],
                design["delivery_days"],
            ),
        )


def _open_connection(database_path: str) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    if database_path != ":memory:":
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if database_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the per-request SQLite connection."""
    if "db" not in g:
        g.db = _open_connection(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(error: BaseException | None = None) -> None:
    """Close the per-request SQLite connection if open."""
    del error
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app: Flask | None = None) -> None:
    """Create database tables, apply additive migrations, and optionally seed demo designs."""
    if app is not None:
        with app.app_context():
            conn = get_db()
            conn.executescript(SCHEMA_SQL)
            _migrate_table_columns(conn, "designs", DESIGN_COLUMN_MIGRATIONS)
            _migrate_table_columns(conn, "freelancer_profiles", FREELANCER_PROFILE_MIGRATIONS)
            _migrate_customization_status_constraint(conn)
            if app.config.get("ENABLE_DEMO_SEED", True):
                seed_demo_designs(conn)
            conn.commit()
    else:
        conn = get_db()
        conn.executescript(SCHEMA_SQL)
        _migrate_table_columns(conn, "designs", DESIGN_COLUMN_MIGRATIONS)
        _migrate_table_columns(conn, "freelancer_profiles", FREELANCER_PROFILE_MIGRATIONS)
        _migrate_customization_status_constraint(conn)
        if current_app.config.get("ENABLE_DEMO_SEED", True):
            seed_demo_designs(conn)
        conn.commit()


def check_db_health() -> tuple[bool, str]:
    """Verify database connectivity and return (is_healthy, detail)."""
    try:
        conn = get_db()
        conn.execute("SELECT 1").fetchone()
        return True, "connected"
    except sqlite3.Error as exc:
        return False, str(exc)


def register_db_commands(app: Flask) -> None:
    """Register database teardown hooks and Flask CLI commands."""
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Initialize the BriefReady SQLite database schema."""
        init_db()
        print(f"Initialized database at {app.config['DATABASE_PATH']}")
