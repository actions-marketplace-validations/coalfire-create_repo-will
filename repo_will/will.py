"""Read WILL.md, decide what (if anything) should happen, and do it.

WILL.md is ordinary Markdown for people, plus one ```toml block for the machine:

    ```toml
    maintainers = ["alice"]          # whose silence counts
    warn_after_days = 150            # open an "are you still here?" issue
    act_after_days = 180             # carry out the will (and at least 30 days after the warning)
    [[heirs]]
    github = "bob"
    permission = "maintain"          # pull, triage, push, maintain or admin
    [notice]
    pin = true
    text = "The maintainer has been inactive since {last_seen}. @bob now looks after this project."
    ```

Safety rules, by design: it never deletes, archives, transfers ownership or removes anyone. It only adds
heirs as collaborators and posts a notice. Any activity by any maintainer, including a comment on the
warning issue, resets the clock.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

PERMISSIONS = ("pull", "triage", "push", "maintain", "admin")
WARN_TITLE = "WILL.md: are the maintainers still here?"
DONE_TITLE = "WILL.md has been carried out"


@dataclass
class Heir:
    github: str
    permission: str = "maintain"


@dataclass
class Will:
    maintainers: list[str]
    warn_after_days: int = 150
    act_after_days: int = 180
    min_warning_days: int = 30
    heirs: list[Heir] = field(default_factory=list)
    notice_text: str = "The maintainers have been inactive since {last_seen}. {heirs} now look after this project."
    pin_notice: bool = True


class WillError(ValueError):
    pass


def parse(markdown: str) -> Will:
    m = re.search(r"```toml\s*\n(.*?)```", markdown, re.S)
    if not m:
        raise WillError("WILL.md needs one ```toml block (see the example in the README)")
    data = tomllib.loads(m.group(1))
    maint = data.get("maintainers") or []
    if not maint or not all(isinstance(x, str) and x for x in maint):
        raise WillError("'maintainers' must list at least one GitHub username")
    heirs = []
    for h in data.get("heirs", []):
        perm = h.get("permission", "maintain")
        if perm not in PERMISSIONS:
            raise WillError(f"heir {h.get('github')!r}: permission must be one of {', '.join(PERMISSIONS)}")
        if not h.get("github"):
            raise WillError("every [[heirs]] entry needs a github username")
        if h["github"] in maint:
            raise WillError(f"{h['github']} is both a maintainer and an heir")
        heirs.append(Heir(h["github"], perm))
    if not heirs:
        raise WillError("name at least one [[heirs]] entry")
    w = Will(maint, int(data.get("warn_after_days", 150)), int(data.get("act_after_days", 180)),
             int(data.get("min_warning_days", 30)), heirs)
    if not 30 <= w.warn_after_days < w.act_after_days:
        raise WillError("need 30 <= warn_after_days < act_after_days")
    notice = data.get("notice", {})
    w.notice_text = notice.get("text", w.notice_text)
    w.pin_notice = bool(notice.get("pin", True))
    return w


@dataclass
class Decision:
    action: str          # NOTHING, WARN, WAIT, ACT, DONE
    reason: str
    last_seen: date | None
    idle_days: int | None


def decide(w: Will, today: date, last_seen: date | None, warning_opened: date | None, already_done: bool) -> Decision:
    """Pure function: what should happen today. `last_seen` is the latest public activity of any maintainer."""
    if already_done:
        return Decision("DONE", "the will has already been carried out", last_seen, None)
    if last_seen is None:
        return Decision("NOTHING", "no activity data; refusing to act on missing information", None, None)
    idle = (today - last_seen).days
    if warning_opened and last_seen > warning_opened:
        return Decision("NOTHING", f"a maintainer was active on {last_seen} after the warning; clock reset", last_seen, idle)
    if idle < w.warn_after_days:
        return Decision("NOTHING", f"last maintainer activity {idle} days ago (warn at {w.warn_after_days})", last_seen, idle)
    if warning_opened is None:
        return Decision("WARN", f"{idle} days without maintainer activity", last_seen, idle)
    waited = (today - warning_opened).days
    if idle < w.act_after_days or waited < w.min_warning_days:
        return Decision("WAIT", f"warned {waited} days ago; acting at {w.act_after_days} idle days and "
                                f"{w.min_warning_days} days after the warning", last_seen, idle)
    return Decision("ACT", f"{idle} days without maintainer activity and warned {waited} days ago", last_seen, idle)


def notice(w: Will, last_seen: date | None) -> str:
    heirs = ", ".join("@" + h.github for h in w.heirs)
    return w.notice_text.format(last_seen=last_seen or "unknown", heirs=heirs)
