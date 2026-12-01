# WILL.md

If I stop maintaining this project, I don't want it to die with my GitHub account.

If none of the maintainers below shows any public activity on GitHub for 180 days, and nobody answers the
warning issue for 30 days, the people below get access so they can review pull requests and publish fixes.
Please be kind to the users who depend on this.

```toml
maintainers = ["alice"]
warn_after_days = 150
act_after_days = 180
min_warning_days = 30

[[heirs]]
github = "bob"
permission = "maintain"

[[heirs]]
github = "carol"
permission = "push"

[notice]
pin = true
text = "The original maintainer has been inactive since {last_seen}. {heirs} now look after this project. Thank you for using it."
```

Releases: the PyPI project's "Owners" should also be updated by hand; repo-will cannot do that.
