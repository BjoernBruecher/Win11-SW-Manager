---
name: security-review
description: >-
  Use for repository security reviews and before release builds or publications.
  Review internet-facing code, Windows execution, downloads, imports, registry
  access, and privileged operations, then update SECURITY-REVIEW.md.
---

# Security Review

## Required workflow

- Use the security-review agent or equivalent review for the whole repository.
- Inspect all findings against the actual implementation and preserve a distinction
  between confirmed vulnerabilities and hardening opportunities.
- Update `SECURITY-REVIEW.md` for the release gate. Include the exact 40-character
  reviewed Git commit, the review date, and one of these statuses:
  - `Review status: approved` when no confirmed vulnerability remains unresolved.
  - `Review status: blocked - unresolved confirmed findings` otherwise.
- Use severity and confidence in the findings table. Mark resolved findings explicitly.
- Do not implement fixes while the security-review skill is being used unless the
  follow-up action explicitly asks to fix them.
- If fixes are committed, rerun the security review against the resulting code and
  update the review commit and status.

## Release gate

- A release is not permitted unless `SECURITY-REVIEW.md` exists, has
  `Review status: approved`, and names the current `HEAD` commit or its direct
  parent commit.
- `release.ps1` enforces this gate before linters or executable build actions.
- Do not edit the gate to bypass the security review.
