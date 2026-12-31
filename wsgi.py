"""Production WSGI entry point for BriefReady.

Examples:
    Linux / PaaS (Gunicorn):
        gunicorn wsgi:app --bind 0.0.0.0:5000 --workers 1 --threads 4 --timeout 60

    Windows (Waitress):
        waitress-serve --listen=0.0.0.0:5000 wsgi:app
"""

from __future__ import annotations

from app import create_app

app = create_app()
