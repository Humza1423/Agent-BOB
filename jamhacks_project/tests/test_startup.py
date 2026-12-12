"""Exercise the real script entry point without live credentials, calls or data."""

import os
import runpy
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from flask import Flask
from flask_sqlalchemy import SQLAlchemy

APP = Path(__file__).resolve().parents[1] / "app.py"


def start(path):
    def isolated_db(app):
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(path)
        return SQLAlchemy(app)

    services = ("dotenv", "openai", "vapi_python", "vosk", "flask_cors", "requests")
    with (
        patch.dict(os.environ, {}, clear=True),
        patch.dict(sys.modules, {name: MagicMock() for name in services}),
        patch("flask_sqlalchemy.SQLAlchemy", side_effect=isolated_db),
        patch.object(Flask, "run") as serve,
    ):
        scope = runpy.run_path(str(APP), run_name="__main__")
        serve.assert_called_once()
        with scope["app"].app_context():
            scope["db"].engine.dispose()


class StartupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fresh.sqlite"
        self.conn = sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)

    def test_first_boot(self):
        start(self.path)
        self.assertEqual(
            self.conn.execute("SELECT count(*) FROM accounts").fetchone(), (0,)
        )

    def test_existing_accounts_survive_restarts(self):
        rows = [
            (i, f"user{i}@example.invalid", f"user{i}", "dummy", f"v{i}", str(i))
            for i in range(1, 4)
        ]
        with self.conn:
            self.conn.execute("""CREATE TABLE accounts (
                id INTEGER PRIMARY KEY, email TEXT, username TEXT,
                password_hash TEXT, voice_id TEXT, phone_number TEXT)""")
            self.conn.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?)", rows)
        for _ in range(2):
            start(self.path)
            saved = self.conn.execute("SELECT * FROM accounts ORDER BY id").fetchall()
            self.assertEqual(saved, rows)
