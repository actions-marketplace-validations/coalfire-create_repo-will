"""The few GitHub API calls repo-will needs (stdlib only)."""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")


def token() -> str:
    t = os.environ.get("WILL_TOKEN") or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


class GitHub:
    def __init__(self, repo: str, tok: str | None = None):
        self.repo, self.tok = repo, tok if tok is not None else token()

    def call(self, method: str, path: str, body: dict | None = None):
        url = path if path.startswith("http") else f"{API}{path}"
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "repo-will",
                                              **({"Authorization": f"Bearer {self.tok}"} if self.tok else {})})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
        return json.loads(raw) if raw else None

    def graphql(self, query: str, variables: dict):
        return self.call("POST", "/graphql", {"query": query, "variables": variables})

    # ---- reading -----------------------------------------------------------------------------------
    def read_will(self) -> str | None:
        for path in ("WILL.md", ".github/WILL.md"):
            try:
                data = self.call("GET", f"/repos/{self.repo}/contents/{path}")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    continue
                raise
            import base64
            return base64.b64decode(data["content"]).decode("utf-8")
        return None

    def last_contribution(self, user: str, today: date) -> date | None:
        """Latest day with public contributions in the last year (commits, issues, PRs, reviews)."""
        q = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){contributionsCollection(from:$f,to:$t){
               contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
        t = datetime.combine(today, datetime.min.time(), timezone.utc)
        res = self.graphql(q, {"u": user, "f": (t - timedelta(days=364)).isoformat(), "t": t.isoformat()})
        u = (res.get("data") or {}).get("user")
        if not u:
            return None
        days = [d["date"] for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
                for d in w["contributionDays"] if d["contributionCount"] > 0]
        return date.fromisoformat(max(days)) if days else None

    def last_event(self, user: str) -> date | None:
        """Latest public event (includes comments, which the calendar does not count). Covers ~90 days."""
        try:
            ev = self.call("GET", f"/users/{user}/events/public?per_page=1")
        except urllib.error.HTTPError:
            return None
        return date.fromisoformat(ev[0]["created_at"][:10]) if ev else None

    def issue(self, title: str, state: str = "all") -> dict | None:
        items = self.call("GET", f"/repos/{self.repo}/issues?state={state}&labels=will&per_page=100") or []
        return next((i for i in items if i["title"] == title and "pull_request" not in i), None)

    def comment_dates(self, number: int, users: list[str]) -> list[date]:
        cs = self.call("GET", f"/repos/{self.repo}/issues/{number}/comments?per_page=100") or []
        return [date.fromisoformat(c["created_at"][:10]) for c in cs if c["user"]["login"] in users]

    # ---- acting ------------------------------------------------------------------------------------
    def open_issue(self, title: str, body: str) -> dict:
        try:
            self.call("POST", f"/repos/{self.repo}/labels", {"name": "will", "color": "5319e7"})
        except urllib.error.HTTPError:
            pass   # exists
        return self.call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": ["will"]})

    def comment(self, number: int, body: str) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": body})

    def add_collaborator(self, user: str, permission: str) -> str:
        try:
            self.call("PUT", f"/repos/{self.repo}/collaborators/{user}", {"permission": permission})
            return f"invited @{user} with `{permission}` permission"
        except urllib.error.HTTPError as e:
            return f"could not invite @{user} ({e.code}): the WILL_TOKEN secret needs admin rights on this repository"

    def pin(self, node_id: str) -> bool:
        try:
            r = self.graphql("mutation($i:ID!){pinIssue(input:{issueId:$i}){issue{number}}}", {"i": node_id})
            return not r.get("errors")
        except urllib.error.HTTPError:
            return False
