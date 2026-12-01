"""repo-will - a will for your repository. If every maintainer goes quiet, the people you chose get access.

  repo-will check owner/repo            what would happen today (reads only)
  repo-will run owner/repo --execute    do it (the GitHub Action runs this weekly)
  repo-will validate WILL.md            check the file before you commit it
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .github import GitHub
from .will import DONE_TITLE, WARN_TITLE, Decision, WillError, decide, notice, parse


def gather(gh: GitHub, today: date):
    text = gh.read_will()
    if text is None:
        raise SystemExit(f"repo-will: {gh.repo} has no WILL.md")
    w = parse(text)
    seen = []
    for m in w.maintainers:
        seen += [d for d in (gh.last_contribution(m, today), gh.last_event(m)) if d]
    warn = gh.issue(WARN_TITLE, "open")
    if warn:
        seen += gh.comment_dates(warn["number"], w.maintainers)
    done = gh.issue(DONE_TITLE) is not None
    warn_date = date.fromisoformat(warn["created_at"][:10]) if warn else None
    return w, max(seen) if seen else None, warn, warn_date, done


def carry_out(gh: GitHub, w, d: Decision, warn: dict | None, execute: bool) -> list[str]:
    log = []
    if d.action == "WARN":
        body = (f"{' '.join('@' + m for m in w.maintainers)}: there has been no public activity from the maintainers "
                f"for {d.idle_days} days (last seen {d.last_seen}).\n\nThis repository has a [WILL.md](../blob/HEAD/WILL.md). "
                f"If nothing changes, after {w.act_after_days} days without activity and at least {w.min_warning_days} days "
                f"after this issue, these people will be given access: "
                + ", ".join(f"@{h.github} ({h.permission})" for h in w.heirs)
                + ".\n\n**To stop this, any maintainer can simply comment here.**")
        log.append(f"open issue: {WARN_TITLE}")
        if execute:
            gh.open_issue(WARN_TITLE, body)
    elif d.action == "ACT":
        for h in w.heirs:
            log.append(gh.add_collaborator(h.github, h.permission) if execute else f"would invite @{h.github} ({h.permission})")
        text = notice(w, d.last_seen) + "\n\n" + "\n".join(f"- {l}" for l in log) + \
            "\n\nThis was done automatically by [repo-will](https://github.com/coalfire-create/repo-will) as the maintainers asked in WILL.md."
        log.append(f"open{' and pin' if w.pin_notice else ''} issue: {DONE_TITLE}")
        if execute:
            issue = gh.open_issue(DONE_TITLE, text)
            if w.pin_notice and not gh.pin(issue["node_id"]):
                log.append("could not pin the notice (needs admin token)")
            if warn:
                gh.comment(warn["number"], f"The will has been carried out: #{issue['number']}")
    return log


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="repo-will", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"repo-will {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "run"):
        p = sub.add_parser(name)
        p.add_argument("repo", nargs="?", default=os.environ.get("GITHUB_REPOSITORY"))
        p.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
        if name == "run":
            p.add_argument("--execute", action="store_true", help="actually open issues and invite heirs")
    v = sub.add_parser("validate")
    v.add_argument("file", nargs="?", default="WILL.md")
    a = ap.parse_args(argv)
    if a.cmd == "validate":
        try:
            w = parse(Path(a.file).read_text(encoding="utf-8"))
        except (WillError, OSError, ValueError) as e:
            print(f"✗ {a.file}: {e}")
            return 1
        print(f"✓ {a.file}: maintainers {', '.join(w.maintainers)}; warn after {w.warn_after_days} days, act after "
              f"{w.act_after_days}; heirs " + ", ".join(f"{h.github} ({h.permission})" for h in w.heirs))
        return 0
    if not a.repo:
        ap.error("give owner/repo")
    today = date.fromisoformat(a.today) if a.today else date.today()
    gh = GitHub(a.repo)
    try:
        w, last, warn, warn_date, done = gather(gh, today)
    except WillError as e:
        print(f"✗ WILL.md: {e}")
        return 1
    d = decide(w, today, last, warn_date, done)
    print(f"{a.repo}: {d.action} — {d.reason}")
    execute = a.cmd == "run" and a.execute
    for line in carry_out(gh, w, d, warn, execute):
        print(("  did: " if execute else "  plan: ") + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
