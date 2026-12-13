from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from app.api import app


class TestApiRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_root_serves_web_ui_with_info_link(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("DeployDoctor", resp.text)
        self.assertIn('href="/info"', resp.text)

    def test_info_route_serves_architecture_and_walkthrough(self) -> None:
        resp = self.client.get("/info")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Visual End-to-End Architecture Diagram", resp.text)
        self.assertIn("Module-by-Module Code Walkthrough", resp.text)
        self.assertIn("mermaid", resp.text)

    def test_icon_and_favicon_routes(self) -> None:
        for path in ("/icon.svg", "/favicon.ico"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("image/svg+xml", resp.headers["content-type"])
            self.assertIn("<svg", resp.text)

    def test_health_and_samples_routes(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

        samples = self.client.get("/samples")
        self.assertEqual(samples.status_code, 200)
        self.assertGreaterEqual(len(samples.json()), 20)


if __name__ == "__main__":
    unittest.main()
