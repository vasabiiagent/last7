import unittest

from last7 import privacy


class PrivacyTests(unittest.TestCase):
    def test_sensitive_paths(self):
        for p in [".env", ".env.local", "a/id_rsa", "k.pem", "secrets/x.txt",
                  "node_modules/a.js", ".git/config", "credentials.json", ".ssh/known"]:
            self.assertTrue(privacy.is_sensitive_path(p), p)
        for p in ["src/app.py", "README.md", "environment.md"]:
            self.assertFalse(privacy.is_sensitive_path(p), p)

    def test_secret_redaction(self):
        samples = [
            "AKIAABCDEFGHIJKLMNOP",
            "ghp_" + "a" * 30,
            "sk-" + "b" * 24,
            "password = hunter2",
            "api_key: 'abc123'",
            "Authorization: Bearer abcdefghijklmnop1234",
            "postgres://user:pw@host/db",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----",
        ]
        for s in samples:
            out = privacy.redact(s)
            self.assertIn("[REDACTED]", out, s)
        self.assertNotIn("hunter2", privacy.redact("password = hunter2"))
        self.assertNotIn("MIIE", privacy.redact(samples[-1]))

    def test_home_path_hidden(self):
        from pathlib import Path
        out = privacy.redact(f"see {Path.home()}/proj/file.py")
        self.assertNotIn(str(Path.home()), out)

    def test_plain_text_untouched(self):
        self.assertEqual(privacy.redact("Login works; registration fails"),
                         "Login works; registration fails")
