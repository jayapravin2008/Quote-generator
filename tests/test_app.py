import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import MagicMock, patch

import requests

from app import create_app


class QuoteGeneratorTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_quotes.db")
        self.app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "API_URL": "https://dummyjson.com/quotes/random",
                "API_TIMEOUT": 3.0,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    @staticmethod
    def _mock_response(quote: str, author: str, status_code: int = 200) -> MagicMock:
        resp = MagicMock()
        resp.status_code = status_code
        resp.json.return_value = {"id": 1, "quote": quote, "author": author}
        if status_code >= 400:
            resp.raise_for_status.side_effect = requests.exceptions.HTTPError("HTTP error")
        else:
            resp.raise_for_status.return_value = None
        return resp

    def test_backend_fetch_saves_to_sqlite_and_renders(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.return_value = self._mock_response(
                "Simplicity is the soul of efficiency.", "Austin Freeman"
            )
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Simplicity is the soul of efficiency.", html)
        self.assertIn("Austin Freeman", html)
        mock_get.assert_called_once_with(
            "https://dummyjson.com/quotes/random", timeout=3.0
        )

        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT text, author, fetched_at FROM history"
            ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "Simplicity is the soul of efficiency.")
        self.assertEqual(rows[0][1], "Austin Freeman")
        self.assertTrue(rows[0][2])

    def test_duplicate_quotes_are_not_saved_twice(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.return_value = self._mock_response(
                "Stay hungry, stay foolish.", "Steve Jobs"
            )
            self.client.post("/fetch")
            second_response = self.client.post("/fetch")

        self.assertEqual(second_response.status_code, 200)
        html = second_response.get_data(as_text=True)
        self.assertIn("already in your history", html)

        with closing(sqlite3.connect(self.db_path)) as conn:
            count = conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
        self.assertEqual(count, 1)

    def test_history_survives_restart(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.return_value = self._mock_response(
                "Code is like humor.", "Cory House"
            )
            self.client.post("/fetch")

        # Simulate app restart by creating a new Flask app instance on the same DB file
        restarted_app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "API_URL": "https://dummyjson.com/quotes/random",
                "API_TIMEOUT": 3.0,
            }
        )
        restarted_client = restarted_app.test_client()

        with patch("app.requests.get") as mock_get:
            response = restarted_client.get("/")
            mock_get.assert_not_called()

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Code is like humor.", html)
        self.assertIn("Cory House", html)

    def test_shows_last_10_quotes_from_history(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.side_effect = [
                self._mock_response(f"Quote number {i}", f"Author {i}")
                for i in range(1, 13)
            ]
            for _ in range(12):
                resp = self.client.post("/fetch")
                self.assertEqual(resp.status_code, 200)

        html = resp.get_data(as_text=True)
        self.assertIn("Last 10 of 10 max", html)
        for i in range(3, 13):
            self.assertIn(f"Quote number {i}", html)
        self.assertNotIn("Quote number 1&rdquo;", html)
        self.assertNotIn("Quote number 2&rdquo;", html)

        with closing(sqlite3.connect(self.db_path)) as conn:
            total = conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
        self.assertEqual(total, 12)

    def test_api_timeout_shows_friendly_message_and_keeps_working(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.return_value = self._mock_response(
                "First saved quote.", "Author One"
            )
            self.client.post("/fetch")

        with patch(
            "app.requests.get", side_effect=requests.exceptions.Timeout("timed out")
        ):
            response = self.client.post("/fetch")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("timed out", html.lower())
        self.assertIn("First saved quote.", html)

    def test_api_http_error_and_invalid_json_show_friendly_message(self) -> None:
        with patch("app.requests.get") as mock_get:
            mock_get.return_value = self._mock_response("Bad", "Err", status_code=503)
            resp_http_err = self.client.post("/fetch")

        self.assertEqual(resp_http_err.status_code, 200)
        self.assertIn("Could not reach the quotes service", resp_http_err.get_data(as_text=True))

        bad_json_resp = MagicMock()
        bad_json_resp.raise_for_status.return_value = None
        bad_json_resp.json.side_effect = ValueError("No JSON")
        with patch("app.requests.get", return_value=bad_json_resp):
            resp_json_err = self.client.post("/fetch")

        self.assertEqual(resp_json_err.status_code, 200)
        self.assertIn("Could not reach the quotes service", resp_json_err.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
