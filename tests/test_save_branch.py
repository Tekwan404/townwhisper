import tempfile
import unittest
from pathlib import Path

from mod.townwhisper_branch import resolve_branch


class SaveBranchTests(unittest.TestCase):
    def test_persists_by_slot_and_forks_on_rollback(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "branches.json"
            original = resolve_branch(path, 10, 200)
            self.assertEqual(original, resolve_branch(path, 10, 250))
            self.assertNotEqual(original, resolve_branch(path, 11, 250))
            fork = resolve_branch(path, 10, 150)
            self.assertNotEqual(original, fork)
            self.assertEqual(fork, resolve_branch(path, 10, 300))
            self.assertIsNone(resolve_branch(path, 0, 100))
