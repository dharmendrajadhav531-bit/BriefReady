"""Development-only seeding script for BriefReady (2 Consumers, 2 Producers).

Safety guarantees:
- Refuses to run when FLASK_ENV=production.
- Defaults to an isolated database (`database/briefready_dev_demo.db`) so it never
  touches `database/briefready.db`.
- Never runs automatically inside `create_app()`.
- Uses Werkzeug password hashing and prints generated credentials once at runtime.

Usage:
    python scripts/seed_dev_accounts.py
    python scripts/seed_dev_accounts.py --reset
    python scripts/seed_dev_accounts.py --db database/custom_dev.db --reset
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from werkzeug.security import generate_password_hash

from app import create_app
from models.customization import create_customization_request, update_customization_status
from models.design import create_design
from models.quotation import create_quotation, respond_to_quotation
from models.user import create_user, find_user_by_email, update_freelancer_profile
from services.ai_service import analyze_customization_request, build_combined_customization_text

DEFAULT_DEV_DB = BASE_DIR / "database" / "briefready_dev_demo.db"
PROTECTED_LIVE_DB = (BASE_DIR / "database" / "briefready.db").resolve()


def _generate_dev_password() -> str:
    return f"Demo-{secrets.token_urlsafe(9)}9"


def seed_isolated_dev_db(db_path: Path, reset: bool = False) -> dict[str, list[dict[str, str]]]:
    env_name = (os.environ.get("FLASK_ENV") or "development").strip().lower()
    if env_name == "production":
        raise RuntimeError("Refusing to seed test accounts when FLASK_ENV=production.")

    resolved = db_path.resolve()
    if resolved == PROTECTED_LIVE_DB:
        raise RuntimeError(
            "Refusing to seed directly into database/briefready.db. "
            "Use the default isolated path (database/briefready_dev_demo.db) or another --db path."
        )

    if reset and resolved.exists():
        for suffix in ("", "-wal", "-shm"):
            target = Path(str(resolved) + suffix)
            if target.exists():
                target.unlink()

    app = create_app(
        "development",
        config_overrides={
            "DATABASE_PATH": str(resolved),
            "ENABLE_DEMO_SEED": False,
        },
    )

    consumers_spec = [
        {"full_name": "Ananya Patel (Test Consumer 1)", "email": "consumer1.test@briefready.local"},
        {"full_name": "Vikram Rao (Test Consumer 2)", "email": "consumer2.test@briefready.local"},
    ]
    producers_spec = [
        {
            "full_name": "Meera Joshi (Test Producer 1)",
            "email": "producer1.test@briefready.local",
            "headline": "Frontend Designer & E-Commerce UI Specialist [Test Account]",
            "bio": "Test producer profile created by scripts/seed_dev_accounts.py for local hackathon demos.",
            "skills": "UI/UX Design, Responsive Layouts, E-commerce, Conversion Copy",
            "technologies": "HTML5, CSS3, JavaScript, Flask, SQLite",
            "experience": "4 years building storefront and corporate websites (test data)",
            "portfolio_url": "",
            "portfolio_summary": "Demonstrates retail and corporate website templates in an isolated test database.",
            "starting_price": 650.0,
            "currency": "INR",
            "availability": "open",
        },
        {
            "full_name": "Kabir Sen (Test Producer 2)",
            "email": "producer2.test@briefready.local",
            "headline": "SaaS & Creative Studio Web Developer [Test Account]",
            "bio": "Test producer profile created by scripts/seed_dev_accounts.py for local hackathon demos.",
            "skills": "SaaS Design, Portfolio Grids, Accessibility, Performance",
            "technologies": "HTML5, CSS3, Vanilla JS, Python, Jinja2",
            "experience": "5 years building startup and agency sites (test data)",
            "portfolio_url": "",
            "portfolio_summary": "Demonstrates portfolio, hospitality, and SaaS marketing layouts in an isolated test database.",
            "starting_price": 550.0,
            "currency": "INR",
            "availability": "limited",
        },
    ]

    credentials: dict[str, list[dict[str, str]]] = {"consumers": [], "producers": []}

    with app.app_context():
        users: dict[str, dict] = {}
        for spec in consumers_spec:
            existing = find_user_by_email(spec["email"])
            if existing is None:
                pwd = _generate_dev_password()
                user = create_user(spec["full_name"], spec["email"], generate_password_hash(pwd), "client")
                credentials["consumers"].append({"name": spec["full_name"], "email": spec["email"], "password": pwd})
            else:
                user = existing
                credentials["consumers"].append({"name": spec["full_name"], "email": spec["email"], "password": "(unchanged — use --reset to regenerate)"})
            users[spec["email"]] = user

        for spec in producers_spec:
            existing = find_user_by_email(spec["email"])
            if existing is None:
                pwd = _generate_dev_password()
                user = create_user(spec["full_name"], spec["email"], generate_password_hash(pwd), "freelancer")
                credentials["producers"].append({"name": spec["full_name"], "email": spec["email"], "password": pwd})
            else:
                user = existing
                credentials["producers"].append({"name": spec["full_name"], "email": spec["email"], "password": "(unchanged — use --reset to regenerate)"})
            update_freelancer_profile(
                user_id=user["id"],
                headline=spec["headline"],
                bio=spec["bio"],
                skills=spec["skills"],
                technologies=spec["technologies"],
                experience=spec["experience"],
                portfolio_url=spec["portfolio_url"],
                portfolio_summary=spec["portfolio_summary"],
                starting_price=spec["starting_price"],
                currency=spec["currency"],
                availability=spec["availability"],
            )
            users[spec["email"]] = user

        # Seed designs only when fresh (empty designs table) to stay idempotent.
        from models.design import count_published_designs
        if count_published_designs() == 0:
            p1 = users["producer1.test@briefready.local"]
            p2 = users["producer2.test@briefready.local"]

            d1 = create_design(
                freelancer_id=p1["id"],
                title="Loom & Craft Apparel [Test]",
                category="E-commerce",
                summary="Clean clothing catalog layout with product filters and inquiry CTA.",
                description="Test listing demonstrating an apparel storefront ready for customization as either catalog or full checkout.",
                included_pages=["Home", "Catalog", "Lookbook", "About", "Contact"],
                features=["Responsive product grid", "Category filter bar", "Brand story section"],
                technologies=["HTML5", "CSS3", "JavaScript", "Flask"],
                preview_image="images/designs/ecommerce-thread.svg",
                demo_url="",
                base_price=1100.0,
                currency="USD",
                delivery_days=14,
                is_published=True,
            )
            d2 = create_design(
                freelancer_id=p1["id"],
                title="Apex Advisory Site [Test]",
                category="Business",
                summary="Professional corporate layout for consultants and B2B firms.",
                description="Test listing with KPI overview, services matrix, and accessible contact workflow.",
                included_pages=["Home", "Services", "About", "Case Highlights", "Contact"],
                features=["Hero KPI panel", "Service breakdown cards", "Inquiry form"],
                technologies=["HTML5", "CSS3", "JavaScript"],
                preview_image="images/designs/business-nova.svg",
                demo_url="",
                base_price=780.0,
                currency="USD",
                delivery_days=10,
                is_published=True,
            )
            # Unpublished draft owned by Producer 1 to verify drafts stay hidden publicly.
            create_design(
                freelancer_id=p1["id"],
                title="Private Draft Concept [Test]",
                category="Business",
                summary="Unpublished draft design for visibility testing.",
                description="Draft listing that must never appear on /explore or /api/designs.",
                included_pages=["Home"],
                features=["Draft only"],
                technologies=["HTML5", "CSS3"],
                preview_image="images/designs/business-nova.svg",
                demo_url="",
                base_price=400.0,
                currency="USD",
                delivery_days=7,
                is_published=False,
            )

            d3 = create_design(
                freelancer_id=p2["id"],
                title="SignalMetrics SaaS [Test]",
                category="SaaS",
                summary="Software product landing site with embedded analytics dashboard preview.",
                description="Test SaaS marketing template featuring clear pricing tiers and feature highlights.",
                included_pages=["Home", "Features", "Pricing", "FAQ", "Contact"],
                features=["Centered hero CTA", "Dashboard mockup", "Pricing grid"],
                technologies=["HTML5", "CSS3", "JavaScript", "Light/Dark Tokens"],
                preview_image="images/designs/saas-pulse.svg",
                demo_url="",
                base_price=960.0,
                currency="USD",
                delivery_days=12,
                is_published=True,
            )
            d4 = create_design(
                freelancer_id=p2["id"],
                title="Minimal Lens Portfolio [Test]",
                category="Portfolio",
                summary="Editorial portfolio grid for photographers, architects, and creatives.",
                description="Test portfolio listing balancing typography with responsive gallery cards.",
                included_pages=["Home", "Selected Work", "About", "Contact"],
                features=["Masonry gallery", "Caption overlays", "Direct inquiry CTA"],
                technologies=["HTML5", "CSS3", "SVG", "Vanilla JS"],
                preview_image="images/designs/portfolio-lens.svg",
                demo_url="",
                base_price=560.0,
                currency="USD",
                delivery_days=7,
                is_published=True,
            )

            # Seed meaningful test requests & quotations so dashboard charts show live DB counts.
            c1 = users["consumer1.test@briefready.local"]
            c2 = users["consumer2.test@briefready.local"]

            f1 = {
                "color_changes": "Use navy #0F172A and teal accents",
                "font_preferences": "Plus Jakarta Sans",
                "layout_changes": "Keep hero clean with CTA above the fold",
                "pages_changes": "Add FAQ page",
                "features_to_add": "Browse products with search and WhatsApp contact",
                "content_changes": "Replace sample copy with brand story",
                "reference_url": "",
                "additional_instructions": "Launch timeline not decided yet.",
            }
            a1 = analyze_customization_request(d1, f1)
            r1 = create_customization_request(
                design=d1,
                fields=f1,
                combined_request=build_combined_customization_text(f1),
                analysis=a1,
                structured_brief=a1["sections"]["structured_project_brief"],
                client_id=c1["id"],
            )
            q1_v1 = create_quotation(
                customization_request_id=r1["id"],
                freelancer_id=p1["id"],
                price=1350.0,
                currency="USD",
                delivery_days=16,
                work_scope="Initial quote: color update, FAQ page, product search, WhatsApp button.",
                included_deliverables="5 pages, responsive QA",
                exclusions="Payment gateway checkout",
                additional_notes="Initial v1 quote (test data).",
            )
            q1_v2 = create_quotation(
                customization_request_id=r1["id"],
                freelancer_id=p1["id"],
                price=1250.0,
                currency="USD",
                delivery_days=14,
                work_scope="Revised quote: color update, FAQ page, product search, WhatsApp button.",
                included_deliverables="5 pages, responsive QA",
                exclusions="Payment gateway checkout",
                additional_notes="Revised v2 quote (test data).",
            )
            respond_to_quotation(q1_v2["id"], c1["id"], "accepted", "Approved for test workflow.")

            f2 = {
                "color_changes": "Subtle light grey and blue",
                "font_preferences": "Inter",
                "layout_changes": "",
                "pages_changes": "Keep existing 5 pages",
                "features_to_add": "Add demo request form",
                "content_changes": "",
                "reference_url": "",
                "additional_instructions": "Budget around $1,000.",
            }
            a2 = analyze_customization_request(d3, f2)
            r2 = create_customization_request(
                design=d3,
                fields=f2,
                combined_request=build_combined_customization_text(f2),
                analysis=a2,
                structured_brief=a2["sections"]["structured_project_brief"],
                client_id=c1["id"],
            )
            create_quotation(
                customization_request_id=r2["id"],
                freelancer_id=p2["id"],
                price=1050.0,
                currency="USD",
                delivery_days=11,
                work_scope="Customize SaaS colors, typography, and demo inquiry form.",
                included_deliverables="5 pages, mobile testing",
                exclusions="Custom backend analytics",
                additional_notes="Pending consumer decision (test data).",
            )

            f3 = {
                "color_changes": "Keep neutral palette",
                "font_preferences": "",
                "layout_changes": "Add 3-column gallery section",
                "pages_changes": "",
                "features_to_add": "Instagram link in footer",
                "content_changes": "Will share final photos later",
                "reference_url": "",
                "additional_instructions": "",
            }
            a3 = analyze_customization_request(d4, f3)
            r3 = create_customization_request(
                design=d4,
                fields=f3,
                combined_request=build_combined_customization_text(f3),
                analysis=a3,
                structured_brief=a3["sections"]["structured_project_brief"],
                client_id=c2["id"],
            )
            update_customization_status(r3["id"], p2["id"], "reviewing")

            f4 = {
                "color_changes": "Dark navy header",
                "font_preferences": "",
                "layout_changes": "",
                "pages_changes": "Add Team section",
                "features_to_add": "Contact form",
                "content_changes": "",
                "reference_url": "",
                "additional_instructions": "",
            }
            a4 = analyze_customization_request(d2, f4)
            r4 = create_customization_request(
                design=d2,
                fields=f4,
                combined_request=build_combined_customization_text(f4),
                analysis=a4,
                structured_brief=a4["sections"]["structured_project_brief"],
                client_id=c2["id"],
            )
            update_customization_status(r4["id"], p1["id"], "clarification_needed")
            del q1_v1

    return credentials


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed isolated BriefReady dev test accounts.")
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DEV_DB,
        help="Path to isolated dev SQLite DB (default: database/briefready_dev_demo.db).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and recreate the isolated dev DB before seeding.",
    )
    args = parser.parse_args()
    creds = seed_isolated_dev_db(args.db, reset=args.reset)
    print(f"Seeded isolated dev database: {args.db.resolve()}")
    print("\nConsumers:")
    for item in creds["consumers"]:
        print(f"  - {item['email']} | password: {item['password']} | {item['name']}")
    print("\nProducers:")
    for item in creds["producers"]:
        print(f"  - {item['email']} | password: {item['password']} | {item['name']}")


if __name__ == "__main__":
    main()
