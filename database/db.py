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
    currency TEXT NOT NULL DEFAULT 'INR',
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
    currency TEXT NOT NULL DEFAULT 'INR',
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
    currency TEXT NOT NULL DEFAULT 'INR',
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
    currency TEXT NOT NULL DEFAULT 'INR',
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
    customization_request_id INTEGER,
    accepted_quotation_id INTEGER,
    title TEXT NOT NULL,
    raw_idea TEXT NOT NULL DEFAULT '',
    structured_brief TEXT,
    approved_brief TEXT NOT NULL DEFAULT '',
    budget_min REAL CHECK (budget_min IS NULL OR budget_min >= 0),
    budget_max REAL CHECK (budget_max IS NULL OR budget_max >= 0),
    progress_percent INTEGER NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    target_delivery_days INTEGER,
    approved_at TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN (
            'draft', 'submitted', 'request_submitted', 'requirements_clarified',
            'in_review', 'quoted', 'accepted', 'active', 'in_progress',
            'client_review', 'revisions', 'delivered', 'completed', 'cancelled'
        )),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE SET NULL,
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE SET NULL,
    FOREIGN KEY (accepted_quotation_id) REFERENCES customization_quotations (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS quotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    currency TEXT NOT NULL DEFAULT 'INR',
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

CREATE TABLE IF NOT EXISTS design_shortlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    guest_session_key TEXT,
    design_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS project_requirements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customization_request_id INTEGER NOT NULL,
    project_id INTEGER,
    description TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    source TEXT NOT NULL DEFAULT 'client_request',
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'needs_clarification', 'changed')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    updated_by_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE SET NULL,
    FOREIGN KEY (updated_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS requirement_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requirement_id INTEGER NOT NULL,
    customization_request_id INTEGER NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    previous_description TEXT NOT NULL DEFAULT '',
    new_description TEXT NOT NULL DEFAULT '',
    previous_status TEXT NOT NULL DEFAULT '',
    new_status TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    changed_by_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (requirement_id) REFERENCES project_requirements (id) ON DELETE CASCADE,
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS scope_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customization_request_id INTEGER NOT NULL,
    project_id INTEGER,
    quotation_id INTEGER,
    snapshot_label TEXT NOT NULL DEFAULT 'Accepted baseline',
    requirements_json TEXT NOT NULL,
    created_by_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE SET NULL,
    FOREIGN KEY (quotation_id) REFERENCES customization_quotations (id) ON DELETE SET NULL,
    FOREIGN KEY (created_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS project_milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'review', 'completed')),
    due_date TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS project_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    progress_percent INTEGER NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    status_snapshot TEXT NOT NULL DEFAULT 'accepted',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS project_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    uploader_id INTEGER NOT NULL,
    file_kind TEXT NOT NULL DEFAULT 'shared_file'
        CHECK (file_kind IN ('reference_image', 'shared_file')),
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    is_image INTEGER NOT NULL DEFAULT 0 CHECK (is_image IN (0, 1)),
    caption TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (uploader_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customization_request_id INTEGER,
    project_id INTEGER,
    client_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    subject TEXT NOT NULL DEFAULT 'Project conversation',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE SET NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE SET NULL,
    FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    message_type TEXT NOT NULL DEFAULT 'text'
        CHECK (message_type IN ('text', 'attachment', 'system')),
    delivered_at TEXT NOT NULL DEFAULT (datetime('now')),
    read_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS message_attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL,
    conversation_id INTEGER NOT NULL,
    uploader_id INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    is_image INTEGER NOT NULL DEFAULT 0 CHECK (is_image IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (message_id) REFERENCES conversation_messages (id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE,
    FOREIGN KEY (uploader_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    link_url TEXT NOT NULL DEFAULT '',
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    read_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS readiness_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    customization_request_id INTEGER,
    overall_status TEXT NOT NULL,
    score REAL NOT NULL CHECK (score BETWEEN 0 AND 100),
    criteria_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'clarify',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS assistant_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role_scope TEXT NOT NULL CHECK (role_scope IN ('client', 'freelancer')),
    context_type TEXT NOT NULL DEFAULT 'general',
    context_id INTEGER,
    sender TEXT NOT NULL CHECK (sender IN ('user', 'assistant')),
    body TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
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
CREATE INDEX IF NOT EXISTS idx_shortlists_user
    ON design_shortlists (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_shortlists_guest
    ON design_shortlists (guest_session_key, created_at);
CREATE INDEX IF NOT EXISTS idx_project_reqs_request
    ON project_requirements (customization_request_id, is_active);
CREATE INDEX IF NOT EXISTS idx_req_history_req
    ON requirement_history (requirement_id, created_at);
CREATE INDEX IF NOT EXISTS idx_scope_snapshots_req
    ON scope_snapshots (customization_request_id, created_at);
CREATE INDEX IF NOT EXISTS idx_milestones_project
    ON project_milestones (project_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_project_updates_project
    ON project_updates (project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_project_files_project
    ON project_files (project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_conversations_client
    ON conversations (client_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_conversations_freelancer
    ON conversations (freelancer_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_conversations_request
    ON conversations (customization_request_id);
CREATE INDEX IF NOT EXISTS idx_conv_messages_conv
    ON conversation_messages (conversation_id, id);
CREATE INDEX IF NOT EXISTS idx_conv_messages_unread
    ON conversation_messages (conversation_id, sender_id, read_at);
CREATE INDEX IF NOT EXISTS idx_message_attachments_conv
    ON message_attachments (conversation_id, created_at);
CREATE INDEX IF NOT EXISTS idx_notifications_user
    ON notifications (user_id, is_read, created_at);
CREATE INDEX IF NOT EXISTS idx_readiness_history_user
    ON readiness_history (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_assistant_messages_lookup
    ON assistant_messages (user_id, role_scope, context_type, context_id);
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

PROJECTS_COLUMN_MIGRATIONS: list[tuple[str, str]] = [
    ("customization_request_id", "INTEGER"),
    ("accepted_quotation_id", "INTEGER"),
    ("approved_brief", "TEXT NOT NULL DEFAULT ''"),
    ("progress_percent", "INTEGER NOT NULL DEFAULT 0"),
    ("target_delivery_days", "INTEGER"),
    ("approved_at", "TEXT"),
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
        "currency": "INR",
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
                currency TEXT NOT NULL DEFAULT 'INR',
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


def _migrate_projects_status_constraint(conn: sqlite3.Connection) -> None:
    """Upgrade projects CHECK constraint to support full workspace lifecycle statuses."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'projects'"
    ).fetchone()
    if row is None or not row["sql"]:
        return
    table_sql = str(row["sql"])
    if "in_progress" in table_sql and "client_review" in table_sql and "customization_request_id" in table_sql:
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.executescript(
            """
            CREATE TABLE projects_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                freelancer_id INTEGER,
                design_id INTEGER,
                customization_request_id INTEGER,
                accepted_quotation_id INTEGER,
                title TEXT NOT NULL,
                raw_idea TEXT NOT NULL DEFAULT '',
                structured_brief TEXT,
                approved_brief TEXT NOT NULL DEFAULT '',
                budget_min REAL CHECK (budget_min IS NULL OR budget_min >= 0),
                budget_max REAL CHECK (budget_max IS NULL OR budget_max >= 0),
                progress_percent INTEGER NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
                target_delivery_days INTEGER,
                approved_at TEXT,
                status TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN (
                        'draft', 'submitted', 'request_submitted', 'requirements_clarified',
                        'in_review', 'quoted', 'accepted', 'active', 'in_progress',
                        'client_review', 'revisions', 'delivered', 'completed', 'cancelled'
                    )),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE SET NULL,
                FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE SET NULL,
                FOREIGN KEY (customization_request_id) REFERENCES customization_requests (id) ON DELETE SET NULL,
                FOREIGN KEY (accepted_quotation_id) REFERENCES customization_quotations (id) ON DELETE SET NULL
            );

            INSERT INTO projects_new (
                id, client_id, freelancer_id, design_id, customization_request_id,
                accepted_quotation_id, title, raw_idea, structured_brief, approved_brief,
                budget_min, budget_max, progress_percent, target_delivery_days, approved_at,
                status, created_at, updated_at
            )
            SELECT
                id, client_id, freelancer_id, design_id, customization_request_id,
                accepted_quotation_id, title, raw_idea, structured_brief, approved_brief,
                budget_min, budget_max, progress_percent, target_delivery_days, approved_at,
                status, created_at, updated_at
            FROM projects;

            DROP TABLE projects;
            ALTER TABLE projects_new RENAME TO projects;

            CREATE INDEX IF NOT EXISTS idx_projects_client
                ON projects (client_id, status);
            CREATE INDEX IF NOT EXISTS idx_projects_freelancer
                ON projects (freelancer_id, status);
            CREATE INDEX IF NOT EXISTS idx_projects_request
                ON projects (customization_request_id);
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


def _apply_migrations(conn: sqlite3.Connection) -> None:
    _migrate_table_columns(conn, "designs", DESIGN_COLUMN_MIGRATIONS)
    _migrate_table_columns(conn, "freelancer_profiles", FREELANCER_PROFILE_MIGRATIONS)
    _migrate_table_columns(conn, "projects", PROJECTS_COLUMN_MIGRATIONS)
    _migrate_customization_status_constraint(conn)
    _migrate_projects_status_constraint(conn)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_projects_request ON projects (customization_request_id)"
    )


def init_db(app: Flask | None = None) -> None:
    """Create database tables, apply additive migrations, and optionally seed demo designs."""
    if app is not None:
        with app.app_context():
            conn = get_db()
            conn.executescript(SCHEMA_SQL)
            _apply_migrations(conn)
            if app.config.get("ENABLE_DEMO_SEED", True):
                seed_demo_designs(conn)
            conn.commit()
    else:
        conn = get_db()
        conn.executescript(SCHEMA_SQL)
        _apply_migrations(conn)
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
