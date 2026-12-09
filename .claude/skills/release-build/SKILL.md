---
name: release-build
description: >-
  Use when preparing a new Win11-SW-Manager release with release.ps1 and ensure
  the security review and run-linters.ps1 pass before any release build or publication.
---

# Release Build

- Before any release build or publication, invoke the `security-review` skill and
  ensure `SECURITY-REVIEW.md` has `Review status: approved`.
- `release.ps1` verifies the security-review gate before it runs linters or changes
  application version files.
- Confirm the Git worktree is clean before starting. `release.ps1` verifies
  this and runs `run-linters.ps1 -FailOnIssues` before changing the application
  version or building. Do not commit or discard unrelated worktree changes to
  bypass this prerequisite.
- If linting fails, fix the findings and rerun the release command only after
  the lint checks pass.
- Run `.\release.ps1 -Version <major.minor.patch>`. It updates the application
  version, builds the executable, commits and tags the release, pushes the tag,
  and creates a GitHub release.
