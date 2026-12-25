"""The scorer is frozen at 1.2.3 (scorer/CHANGELOG.md). These hashes pin the
files that decide a verdict. If this test fails, the instrument changed: make
it a new version scored next to 1.2.3, never an edit in place."""
import hashlib
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINNED = {
    "scorer/assertions.py": "1afe3b0a8747bfb91f1f16db90369c29ec94cf98cebfb501249820f3ede6c526",
    "scorer/classify.py": "2e899883f34e7b889d6739cc59095a8eb83ee076845db882a68c6ef23e7273b7",
    "scorer/twin_expectations.py": "8e8f8353fce4062ac354968c209deb24b39f7b16a0e5b1deb1da6f4b9af9c49d",
    "scorer/trace.py": "66e9f328011b57132909e53283bd7aaa8a4aa48255f47268e8d6a9da1662ed3a",
}


class TestScorerFrozen(unittest.TestCase):
    def test_version(self):
        from scorer.version import __version__, FROZEN
        self.assertEqual(__version__, "1.2.3")
        self.assertTrue(FROZEN)

    def test_verdict_files_unchanged(self):
        for path, digest in PINNED.items():
            with open(os.path.join(ROOT, path), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), digest, path)


if __name__ == "__main__":
    unittest.main()
