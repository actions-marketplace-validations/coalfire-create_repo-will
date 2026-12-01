# repo-will

[![tests](https://github.com/coalfire-create/repo-will/actions/workflows/test.yml/badge.svg)](https://github.com/coalfire-create/repo-will/actions/workflows/test.yml) ![deps](https://img.shields.io/badge/dependencies-0-brightgreen) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

**A will for your repository.** If every maintainer goes quiet, the people you chose get access.

Projects with thousands of users die because one person changed jobs, burned out, or worse, and nobody
else can merge a fix. Everyone knows the answer is "add a second maintainer before you need one." Almost
nobody does it, because it means handing out access today for a problem that may never come.

`repo-will` lets you decide now and hand over later, only if it is needed. You write a `WILL.md`; a weekly
GitHub Action watches for your public activity; if you disappear, it warns first, waits, and then gives your
chosen heirs access and pins a notice for your users.

## 1. Write WILL.md

Plain Markdown for people, plus one `toml` block for the machine ([full example](examples/WILL.md)):

````markdown
# WILL.md

If I stop maintaining this project, I don't want it to die with my GitHub account.

```toml
maintainers = ["alice"]
warn_after_days = 150      # open an "are you still here?" issue
act_after_days = 180       # then carry out the will, at least 30 days after the warning

[[heirs]]
github = "bob"
permission = "maintain"    # pull, triage, push, maintain or admin

[notice]
pin = true
text = "The original maintainer has been inactive since {last_seen}. {heirs} now look after this project."
```
````

Check it: `pip install git+https://github.com/coalfire-create/repo-will && repo-will validate WILL.md`

## 2. Add the workflow

```yaml
# .github/workflows/will.yml
on:
  schedule: [{ cron: "0 9 * * 1" }]   # Mondays
  workflow_dispatch:
jobs:
  will:
    runs-on: ubuntu-latest
    permissions: { issues: write, contents: read }
    steps:
      - uses: actions/checkout@v4
      - uses: coalfire-create/repo-will@v0
        with:
          execute: "true"
          token: ${{ secrets.WILL_TOKEN }}   # fine-grained token with Administration: write on this repo
```

Without `WILL_TOKEN` the action can still warn and post the notice, but inviting heirs needs admin rights,
so it will say so in the notice instead.

## What happens

| maintainers' last public activity | what repo-will does |
|---|---|
| under `warn_after_days` | nothing |
| over `warn_after_days` | opens **"WILL.md: are the maintainers still here?"** and @-mentions you |
| any maintainer active again, or comments on that issue | the clock resets |
| over `act_after_days` **and** the warning is at least 30 days old | invites the heirs with their permissions, opens and pins a notice |

"Activity" is anything on your public GitHub contribution calendar (commits, issues, pull requests,
reviews in any repository) plus your recent public events and comments on the warning issue.

## What it will never do

It never deletes, archives, transfers ownership, removes collaborators or changes settings. It only adds
the heirs you named and posts a notice. If it cannot read activity data, it does nothing. Package registry
ownership (PyPI, npm) is outside GitHub, so say in WILL.md who should get it and arrange that by hand.

```bash
repo-will check owner/repo     # what would happen today, read-only
```

## 한국어 요약

메인테이너 한 명이 사라지면 사용자 수천 명이 쓰는 프로젝트도 멈춰요. `WILL.md`에 "내가 180일 동안 아무 활동이
없으면 이 사람들에게 권한을 줘"라고 적어 두면, 매주 도는 GitHub Action이 먼저 경고 이슈를 열고, 그래도 답이
없으면 정해 둔 사람을 협업자로 초대하고 안내문을 고정해요. 삭제·소유권 이전 같은 되돌릴 수 없는 일은 절대 하지 않아요.

## License

MIT. Author: Jeonghan Lee ([ORCID 0009-0002-3455-4776](https://orcid.org/0009-0002-3455-4776)).
