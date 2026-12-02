---
name: release-build
description: >-
  Use when preparing a new Win11-SW-Manager release with release.ps1 and ensure
  run-linters.ps1 passes before any release build or publication.
---

# Release Build

Before creating a release with `release.ps1`:

- Run `.\run-linters.ps1 -FailOnIssues` from the repository root.
- Do not run `release.ps1` if the lint command exits unsuccessfully or reports
  any issues. Fix the lint findings, rerun the linters, and proceed only after
  a clean result.
- Confirm the Git worktree is clean before starting. `release.ps1` updates the
  application version, builds the executable, commits and tags the release,
  pushes the tag, and creates a GitHub release. Do not commit or discard
  unrelated worktree changes to bypass this prerequisite.
- When the lint gate passes and the worktree is clean, run
  `.\release.ps1 -Version <major.minor.patch>`.
