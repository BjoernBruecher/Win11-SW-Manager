---
name: git-commit-message
description: >-
  Use whenever the user asks for a Git commit message, commit title, check-in
  comment, or copy-ready summary of changes.
---

# Git Commit Message

Use this skill whenever a commit message or check-in comment is requested for
this repository.

## Review the complete change set

- Inspect the worktree, current branch, upstream, and recent Git history before
  drafting. Do not rely on conversation history or `git status` alone.
- When the branch has an upstream, use the merge base of `HEAD` and its
  upstream as the comparison baseline. Review all tracked changes from that
  baseline through the worktree, including committed, staged, and unstaged
  changes, and inventory untracked files separately.
- If there is no upstream, inspect the `HEAD` reflog for the most recent
  checkout point. If no checkout point is available, use `HEAD` as the
  baseline and state that limitation when reporting scope.
- Read enough of the changed files to summarize the actual changes. Include
  relevant code, tests, documentation, and configuration; do not omit an
  independent change just because it is outside the main feature.
- Preserve unrelated worktree changes. Never commit, stage, reset, or discard
  changes unless the user separately requests that action.

## Follow `.gitlint`

Read the current `.gitlint` before composing the message and follow its active
rules. The current configuration requires:

- A title matching the configured Conventional Commit types:
  `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`,
  `style`, or `test`.
- An optional lowercase scope, optional `!`, and the required `: ` separator.
- A title no longer than 100 characters and no case-insensitive `wip` word.
- Body lines no longer than 100 characters.

Also follow active default gitlint rules, including avoiding trailing
punctuation and leading or trailing whitespace. If `.gitlint` changes, use its
current rules rather than relying on this summary. Run gitlint against the
draft when available; do not create a commit just to validate the message.

## Output

- Return one concise, copy-ready Markdown fenced block containing only the
  message: a valid title, a blank line, and a body that covers all relevant
  changes since the comparison baseline.
- Use a `text` code fence so the raw commit message can be copied without
  Markdown formatting being included.
- Keep each body line within the configured limit. Use short paragraphs or
  Markdown bullets when they make the change summary clearer.
- Do not claim tests passed, files changed, or behavior added unless verified.
- Do not add a heading, label, or explanation inside or around the block unless
  the user asks for a separate report or another output format.
