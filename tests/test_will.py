import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from repo_will import cli  # noqa: E402
from repo_will.will import WillError, decide, notice, parse  # noqa: E402

EXAMPLE = (ROOT / "examples" / "WILL.md").read_text(encoding="utf-8")
T = date(2027, 6, 1)


def ago(n):
    return T - timedelta(days=n)


class Parse(unittest.TestCase):
    def test_example(self):
        w = parse(EXAMPLE)
        self.assertEqual(w.maintainers, ["alice"])
        self.assertEqual([(h.github, h.permission) for h in w.heirs], [("bob", "maintain"), ("carol", "push")])
        self.assertIn("@bob, @carol", notice(w, date(2027, 1, 1)))

    def test_rejects(self):
        bad = [
            "no block",
            "```toml\nmaintainers = []\n[[heirs]]\ngithub='b'\n```",
            "```toml\nmaintainers = ['a']\n```",                                           # no heirs
            "```toml\nmaintainers = ['a']\n[[heirs]]\ngithub='b'\npermission='owner'\n```",  # bad permission
            "```toml\nmaintainers = ['a']\n[[heirs]]\ngithub='a'\n```",                    # heir is maintainer
            "```toml\nmaintainers = ['a']\nwarn_after_days=200\nact_after_days=100\n[[heirs]]\ngithub='b'\n```",
        ]
        for b in bad:
            with self.assertRaises(WillError, msg=b):
                parse(b)


class Decide(unittest.TestCase):
    def setUp(self):
        self.w = parse(EXAMPLE)

    def test_active(self):
        self.assertEqual(decide(self.w, T, ago(10), None, False).action, "NOTHING")

    def test_warn(self):
        self.assertEqual(decide(self.w, T, ago(151), None, False).action, "WARN")

    def test_wait_until_both_conditions(self):
        self.assertEqual(decide(self.w, T, ago(170), ago(20), False).action, "WAIT")   # idle too short
        self.assertEqual(decide(self.w, T, ago(200), ago(10), False).action, "WAIT")   # warning too recent

    def test_act(self):
        self.assertEqual(decide(self.w, T, ago(200), ago(40), False).action, "ACT")

    def test_activity_after_warning_resets(self):
        self.assertEqual(decide(self.w, T, ago(20), ago(40), False).action, "NOTHING")

    def test_missing_data_never_acts(self):
        self.assertEqual(decide(self.w, T, None, ago(400), False).action, "NOTHING")

    def test_done_is_final(self):
        self.assertEqual(decide(self.w, T, ago(999), ago(400), True).action, "DONE")


class FakeGH:
    def __init__(self, last, warn=None, done=False):
        self.repo, self.last, self.warn, self.done, self.calls = "o/r", last, warn, done, []

    def read_will(self):
        return EXAMPLE

    def last_contribution(self, user, today):
        return self.last

    def last_event(self, user):
        return None

    def issue(self, title, state="all"):
        if "carried out" in title:
            return {"number": 9} if self.done else None
        return self.warn

    def comment_dates(self, number, users):
        return []

    def open_issue(self, title, body):
        self.calls.append(("issue", title))
        return {"number": 5, "node_id": "X"}

    def add_collaborator(self, user, perm):
        self.calls.append(("invite", user, perm))
        return f"invited @{user}"

    def pin(self, node):
        self.calls.append(("pin",))
        return True

    def comment(self, n, body):
        self.calls.append(("comment", n))


class Execute(unittest.TestCase):
    def run_with(self, gh, execute):
        w, last, warn, warn_date, done = cli.gather(gh, T)
        d = decide(w, T, last, warn_date, done)
        return d, cli.carry_out(gh, w, d, warn, execute)

    def test_dry_run_changes_nothing(self):
        gh = FakeGH(ago(200), {"number": 3, "created_at": ago(40).isoformat() + "T00:00:00Z"})
        d, log = self.run_with(gh, execute=False)
        self.assertEqual(d.action, "ACT")
        self.assertEqual(gh.calls, [])
        self.assertTrue(any("would invite @bob" in l for l in log))

    def test_execute_invites_and_pins(self):
        gh = FakeGH(ago(200), {"number": 3, "created_at": ago(40).isoformat() + "T00:00:00Z"})
        self.run_with(gh, execute=True)
        self.assertIn(("invite", "bob", "maintain"), gh.calls)
        self.assertIn(("invite", "carol", "push"), gh.calls)
        self.assertIn(("pin",), gh.calls)
        self.assertIn(("comment", 3), gh.calls)

    def test_warn_opens_issue(self):
        gh = FakeGH(ago(160))
        self.run_with(gh, execute=True)
        self.assertEqual(gh.calls, [("issue", "WILL.md: are the maintainers still here?")])


if __name__ == "__main__":
    unittest.main()
