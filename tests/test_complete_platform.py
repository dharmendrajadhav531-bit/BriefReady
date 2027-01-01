"""Comprehensive automated tests for BriefReady Complete Product Implementation."""

from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from app import create_app


def _extract_csrf(html: str) -> str:
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    if m:
        return m.group(1)
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ""


class TestCompleteBriefReadyPlatform(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "complete_test.db")
        self.upload_dir = str(Path(self._tmp.name) / "uploads")
        self.att_dir = str(Path(self._tmp.name) / "attachments")
        self.app = create_app(
            "testing",
            config_overrides={
                "DATABASE_PATH": self.db_path,
                "UPLOAD_FOLDER": self.upload_dir,
                "ATTACHMENT_FOLDER": self.att_dir,
                "ENABLE_DEMO_SEED": True,
                "AI_PROVIDER": "",
                "AI_API_KEY": "",
            },
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _register(self, client, name: str, email: str, role: str, password: str = "Pass12345") -> str:
        res = client.get("/register")
        csrf = _extract_csrf(res.get_data(as_text=True))
        resp = client.post(
            "/register",
            data={
                "csrf_token": csrf,
                "full_name": name,
                "email": email,
                "password": password,
                "confirm_password": password,
                "role": role,
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        return _extract_csrf(resp.get_data(as_text=True))

    def _login(self, client, email: str, password: str) -> tuple[int, str]:
        res = client.get("/login")
        csrf = _extract_csrf(res.get_data(as_text=True))
        resp = client.post(
            "/login",
            data={"csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )
        return resp.status_code, _extract_csrf(resp.get_data(as_text=True))

    def _png_bytes(self) -> bytes:
        # Minimal valid 1x1 PNG
        return (
            b"\x89PNG\r\n\x1a\n"
            b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
            b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )

    def test_homepage_and_new_ai_readiness_ecommerce_intelligence(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        html = home.get_data(as_text=True)
        self.assertIn("Turn Your Website Idea Into a", html)
        self.assertIn("Clear Project Brief.", html)
        self.assertIn("Explore Designs", html)
        self.assertIn("Create Your Project Brief", html)
        self.assertIn("Featured Website Designs", html)

        # E-commerce depth: assumptions, prioritized questions, 7-criteria readiness
        cl = self.client.post(
            "/api/ai/clarify",
            json={"request": "I need a premium clothing website to sell products."},
        )
        self.assertEqual(cl.status_code, 200)
        data = cl.get_json()
        self.assertFalse(data["llm_connected"])
        assumptions = data["assumptions_requiring_confirmation"]
        topics = " ".join(a["topic"].lower() for a in assumptions)
        for expected in ("payment", "customer accounts", "inventory", "shipping", "product catalogue", "required pages", "content"):
            self.assertIn(expected, topics)
        readiness = data["readiness_indicator"]
        self.assertEqual(len(readiness["criteria"]), 7)
        self.assertIn(readiness["overall_status"], {"Confirmed", "Partially Confirmed", "Missing", "To Be Discussed"})
        self.assertIn("does not guarantee", readiness["disclaimer"].lower())
        q_priorities = {q.get("priority") for q in data["sections"]["questions_to_ask_client"]}
        self.assertTrue(q_priorities.issubset({"High", "Medium", "Low"}))

    def test_design_comparison_shortlist_max_three_and_suitability(self) -> None:
        designs = self.client.get("/api/designs").get_json()["designs"]
        self.assertGreaterEqual(len(designs), 4)
        csrf = _extract_csrf(self.client.get("/explore").get_data(as_text=True))

        # Add 3 designs succeeds, 4th blocked
        for idx in range(3):
            r = self.client.post(
                f"/api/shortlist/{designs[idx]['id']}",
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(r.status_code, 200)
        r4 = self.client.post(
            f"/api/shortlist/{designs[3]['id']}",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(r4.status_code, 400)
        cmp_page = self.client.get("/compare?requirements=clothing+catalog+contact&max_budget=1000&max_days=14")
        self.assertEqual(cmp_page.status_code, 200)
        body = cmp_page.get_data(as_text=True)
        self.assertIn("Suitability Analysis", body)
        self.assertIn("No artificial ratings or scores are invented", body)

        # Filters on /explore
        f_res = self.client.get("/explore?skill=Flask&min_price=100&max_price=2000")
        self.assertEqual(f_res.status_code, 200)

    def test_full_e2e_workflow_approvals_workspace_messaging_scope_change_and_analytics(self) -> None:
        c_client = self.app.test_client()
        c_other = self.app.test_client()
        f_client = self.app.test_client()
        f_other = self.app.test_client()

        c_csrf = self._register(c_client, "Alice Client", "alice@test.local", "client")
        self._register(c_other, "Bob Outsider", "bob@test.local", "client")
        f_csrf = self._register(f_client, "Priya Maker", "priya@test.local", "freelancer")
        self._register(f_other, "Sam Other", "sam@test.local", "freelancer")

        # 1. Freelancer uploads & publishes a design
        create_res = f_client.post(
            "/freelancer/designs/new",
            data={
                "csrf_token": f_csrf,
                "title": "Modern Apparel Shop",
                "category": "E-commerce",
                "summary": "Fast apparel layout with catalog.",
                "description": "Responsive clothing storefront ready for customizations.",
                "included_pages": "Home\nShop\nContact",
                "features": "Product grid\nContact form",
                "technologies": "HTML5, CSS3, Flask",
                "base_price": "900",
                "currency": "INR",
                "delivery_days": "12",
                "is_published": "1",
                "preview_image": (io.BytesIO(self._png_bytes()), "preview.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(create_res.status_code, 200)
        design_id = f_client.get("/api/freelancer/designs").get_json()["designs"][0]["id"]

        # 2. Client runs AI clarify (logs readiness_history) & saves customization request
        cl_res = c_client.post(
            "/api/ai/clarify",
            json={"request": "I need a premium clothing website to sell products online with Stripe."},
        )
        self.assertEqual(cl_res.status_code, 200)
        cust_res = c_client.post(
            f"/api/designs/{design_id}/customize",
            headers={"X-CSRF-Token": c_csrf},
            json={
                "color_changes": "Navy #102B63 and white",
                "features_to_add": "Add product filters and Stripe checkout",
                "base_price": 1.0,  # Attempted tamper — must be ignored!
            },
        )
        self.assertEqual(cust_res.status_code, 201)
        req_id = cust_res.get_json()["id"]
        self.assertEqual(cust_res.get_json()["design_base_price_snapshot"], 900.0)

        # Freelancer got new_request notification
        f_notifs = f_client.get("/api/notifications").get_json()
        self.assertGreaterEqual(f_notifs["unread_count"], 1)

        # 3. Requirement approvals: freelancer accepts one, outsider blocked
        reqs_res = f_client.get(f"/api/requests/{req_id}/requirements")
        self.assertEqual(reqs_res.status_code, 200)
        first_req_id = reqs_res.get_json()["requirements"][0]["id"]
        self.assertEqual(f_other.get(f"/api/requests/{req_id}/requirements").status_code, 403)
        self.assertEqual(c_other.get(f"/api/requests/{req_id}/requirements").status_code, 403)

        upd_ok = f_client.post(
            f"/api/requirements/{first_req_id}/update",
            headers={"X-CSRF-Token": f_csrf},
            json={"status": "accepted"},
        )
        self.assertEqual(upd_ok.status_code, 200)
        self.assertEqual(upd_ok.get_json()["requirement"]["status"], "accepted")

        # 4. No workspace before quote acceptance
        self.assertEqual(c_client.get("/projects/?format=json").get_json()["count"], 0)

        # 5. Freelancer issues Quote v1 ($1200)
        q1_res = f_client.post(
            f"/api/freelancer/requests/{req_id}/quote",
            headers={"X-CSRF-Token": f_csrf},
            json={
                "price": "1200",
                "currency": "INR",
                "delivery_days": "15",
                "work_scope": "Build apparel storefront with product catalog and Stripe integration.",
            },
        )
        self.assertEqual(q1_res.status_code, 201)
        q1_id = q1_res.get_json()["id"]

        # 6. Client accepts Quote v1 -> workspace activates + baseline snapshot captured!
        acc_res = c_client.post(
            f"/api/client/quotations/{q1_id}/respond",
            headers={"X-CSRF-Token": c_csrf},
            json={"decision": "accepted", "response_note": "Approved!"},
        )
        self.assertEqual(acc_res.status_code, 200)
        proj_id = acc_res.get_json()["project_id"]
        self.assertIsNotNone(proj_id)

        # Outsiders cannot open workspace
        self.assertEqual(c_other.get(f"/projects/{proj_id}").status_code, 403)
        self.assertEqual(f_other.get(f"/projects/{proj_id}").status_code, 403)

        # 7. Editing an accepted requirement bumps version and marks 'changed' (never silent overwrite!)
        edit_res = c_client.post(
            f"/api/requirements/{first_req_id}/update",
            headers={"X-CSRF-Token": c_csrf},
            json={"description": "Changed requirement wording with extra mobile wishlist feature."},
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(edit_res.get_json()["requirement"]["status"], "changed")
        self.assertGreater(edit_res.get_json()["requirement"]["version"], 2)

        # Adding a new requirement triggers Scope-Change Intelligence delta!
        add_req = c_client.post(
            f"/api/requests/{req_id}/requirements",
            headers={"X-CSRF-Token": c_csrf},
            json={"description": "Add multi-currency tax calculator", "category": "Scope Addition"},
        )
        self.assertEqual(add_req.status_code, 201)
        diff = c_client.get(f"/api/projects/{proj_id}/scope-diff").get_json()
        self.assertTrue(diff["has_baseline"])
        self.assertTrue(diff["has_changes"])
        self.assertEqual(len(diff["new_requirements"]), 1)
        self.assertEqual(len(diff["modified_requirements"]), 1)

        # 8. Freelancer submits revised Quote v2 ($1450); Quote v1 remains intact at $1200!
        q2_res = f_client.post(
            f"/api/freelancer/requests/{req_id}/quote",
            headers={"X-CSRF-Token": f_csrf},
            json={
                "price": "1450",
                "currency": "INR",
                "delivery_days": "18",
                "work_scope": "Original scope plus multi-currency tax calculator and wishlist.",
            },
        )
        self.assertEqual(q2_res.status_code, 201)
        self.assertEqual(q2_res.get_json()["version_number"], 2)
        # Quote v1 is still accepted until client explicitly accepts v2
        q1_check = c_client.get(f"/api/quotations/{q1_id}").get_json()
        self.assertEqual(q1_check["status"], "accepted")
        self.assertEqual(q1_check["price"], 1200.0)

        # Client accepts v2 -> v1 preserved in history as superseded at $1200
        q2_id = q2_res.get_json()["id"]
        c_client.post(
            f"/api/client/quotations/{q2_id}/respond",
            headers={"X-CSRF-Token": c_csrf},
            json={"decision": "accepted"},
        )
        q1_after = c_client.get(f"/api/quotations/{q1_id}").get_json()
        self.assertEqual(q1_after["status"], "superseded")
        self.assertEqual(q1_after["price"], 1200.0)

        # 9. Two-way messaging with attachment + upload security + participant-only auth
        conv_res = c_client.get(f"/messages/start/project/{proj_id}", follow_redirects=False)
        conv_id = int(conv_res.headers["Location"].rstrip("/").split("/")[-1])

        # Send text + valid PNG attachment from client
        m1 = c_client.post(
            f"/api/messages/{conv_id}/send",
            headers={"X-CSRF-Token": c_csrf},
            data={
                "csrf_token": c_csrf,
                "body": "Here is our brand reference image.",
                "attachment": (io.BytesIO(self._png_bytes()), "brand.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(m1.status_code, 201)
        att_id = m1.get_json()["message"]["attachments"][0]["id"]

        # Reject spoofed executable disguised as .png
        bad_att = c_client.post(
            f"/api/messages/{conv_id}/send",
            headers={"X-CSRF-Token": c_csrf},
            data={
                "csrf_token": c_csrf,
                "body": "bad file",
                "attachment": (io.BytesIO(b"not-a-real-png"), "fake.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_att.status_code, 400)

        # Outsider blocked from reading conversation or downloading attachment
        self.assertEqual(c_other.get(f"/api/messages/{conv_id}").status_code, 403)
        self.assertEqual(f_other.get(f"/attachments/{att_id}").status_code, 404)
        with f_client.get(f"/attachments/{att_id}") as attachment_response:
            self.assertEqual(attachment_response.status_code, 200)
            self.assertEqual(attachment_response.get_data(), self._png_bytes())

        # Freelancer replies -> client sees message via after_id polling
        m2 = f_client.post(
            f"/api/messages/{conv_id}/send",
            headers={"X-CSRF-Token": f_csrf},
            json={"body": "Got the reference! Starting build now."},
        )
        self.assertEqual(m2.status_code, 201)
        poll = c_client.get(f"/api/messages/{conv_id}?after_id={m1.get_json()['message']['id']}").get_json()
        self.assertEqual(len(poll["messages"]), 1)
        self.assertIn("Got the reference", poll["messages"][0]["body"])

        # 10. Both contextual AI assistants obey role/ownership
        ca = c_client.post(
            "/api/assistant/client",
            headers={"X-CSRF-Token": c_csrf},
            json={"prompt": "Review my brief and unanswered questions", "request_id": req_id},
        )
        self.assertEqual(ca.status_code, 200)
        self.assertFalse(ca.get_json()["llm_connected"])
        self.assertEqual(c_other.post(
            "/api/assistant/client",
            headers={"X-CSRF-Token": _extract_csrf(c_other.get("/client/dashboard").get_data(as_text=True))},
            json={"prompt": "Leak test", "request_id": req_id},
        ).status_code, 403)

        fa = f_client.post(
            "/api/assistant/freelancer",
            headers={"X-CSRF-Token": f_csrf},
            json={"prompt": "Draft a quotation outline and explain scope changes", "request_id": req_id},
        )
        self.assertEqual(fa.status_code, 200)
        self.assertIn("Scope", fa.get_json()["message"])

        # 11. Analytics endpoints (10 Consumer + 12 Producer metrics + filters + isolation)
        c_ana = c_client.get("/api/client/analytics?range=30d&granularity=day").get_json()
        for key in (
            "requests_by_status", "requests_over_time", "quotations_over_time",
            "quotations_by_status", "quoted_price_comparison", "project_progress",
            "readiness_history", "recent_activity", "monthly_activity", "spending_commitments",
        ):
            self.assertIn(key, c_ana)
        # Commitment reflects v2 ($1450) ONLY, not double-counted ($2650)
        self.assertEqual(c_ana["spending_commitments"][0]["committed_total"], 1450.0)
        # Other consumer sees zero leakage
        c_other_ana = c_other.get("/api/client/analytics").get_json()
        self.assertEqual(c_other_ana["requests_total"], 0)
        self.assertEqual(c_other_ana["spending_commitments"], [])

        f_ana = f_client.get("/api/freelancer/analytics?range=90d&granularity=week").get_json()
        for key in (
            "requests_over_time", "requests_by_status", "published_vs_draft",
            "designs_by_category", "acceptance_rate_percent", "quotations_by_status",
            "quoted_value_over_time", "average_quote_by_currency", "performance_metrics",
            "most_requested_categories", "recent_client_activity", "project_workload",
        ):
            self.assertIn(key, f_ana)
        self.assertEqual(f_ana["acceptance_rate_percent"], 100.0)
        self.assertIn("NOT revenue earned", f_ana["financial_disclaimer"])

    def test_dev_demo_db_two_way_messaging_consumer1_producer2(self) -> None:
        """Test real two-way messaging on an isolated copy of briefready_dev_demo.db."""
        src = Path(__file__).resolve().parent.parent / "database" / "briefready_dev_demo.db"
        if not src.exists():
            self.skipTest("database/briefready_dev_demo.db not present")

        demo_copy = str(Path(self._tmp.name) / "dev_demo_copy.db")
        shutil.copy2(src, demo_copy)

        demo_app = create_app(
            "testing",
            config_overrides={
                "DATABASE_PATH": demo_copy,
                "ATTACHMENT_FOLDER": self.att_dir,
                "ENABLE_DEMO_SEED": False,
            },
        )
        c1 = demo_app.test_client()
        p2 = demo_app.test_client()

        s1, c1_csrf = self._login(c1, "consumer1.test@briefready.local", "Demo-I-xxsxki-vTh9")
        s2, p2_csrf = self._login(p2, "producer2.test@briefready.local", "Demo-h1ImmoNJt3C49")
        self.assertEqual(s1, 200)
        self.assertEqual(s2, 200)

        # Find a published design owned by Producer 2 via API
        all_designs = c1.get("/api/designs").get_json()["designs"]
        p2_design = next(d for d in all_designs if "Kabir" in d["freelancer_name"] or "SignalMetrics" in d["title"])

        # Consumer 1 submits customization request for Producer 2's design
        r_save = c1.post(
            f"/api/designs/{p2_design['id']}/customize",
            headers={"X-CSRF-Token": c1_csrf},
            json={"color_changes": "Light blue #EAF2FF hero", "features_to_add": "Pricing FAQ"},
        )
        self.assertEqual(r_save.status_code, 201)
        req_id = r_save.get_json()["id"]

        # Open conversation & verify two-way communication
        conv_redirect = c1.get(f"/messages/start/request/{req_id}", follow_redirects=False)
        self.assertEqual(conv_redirect.status_code, 302)
        conv_id = int(conv_redirect.headers["Location"].rstrip("/").split("/")[-1])

        send_c1 = c1.post(
            f"/api/messages/{conv_id}/send",
            headers={"X-CSRF-Token": c1_csrf},
            json={"body": "Hi Producer 2, can you review my customization request?"},
        )
        self.assertEqual(send_c1.status_code, 201)

        inbox_p2 = p2.get("/api/messages/conversations").get_json()
        self.assertGreaterEqual(inbox_p2["total_unread"], 1)

        send_p2 = p2.post(
            f"/api/messages/{conv_id}/send",
            headers={"X-CSRF-Token": p2_csrf},
            json={"body": "Hi Consumer 1, reviewing it now and will send a quote shortly."},
        )
        self.assertEqual(send_p2.status_code, 201)

        thread_c1 = c1.get(f"/api/messages/{conv_id}").get_json()
        self.assertEqual(len(thread_c1["messages"]), 2)
        self.assertIn("reviewing it now", thread_c1["messages"][1]["body"])


if __name__ == "__main__":
    unittest.main()
