# Security Review

Reviewed commit: 81e687b10c7e14c06c6a4b2bd164ccbea71ac2ac
Review date: 2026-12-07
Review status: blocked - unresolved confirmed findings

## Scope

Read-only security review of the repository, including elevated startup, JSON imports,
uninstall execution, Windows registry and icon handling, Winget execution, and installer
downloads.

## Findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | src/admin.py; src/localization.py; src/driver_repository.py; src/program_versions.py | admin.py:38-44; localization.py:35-38; driver_repository.py:134-139; program_versions.py:231-238,256-259 | [Resolved] Elevated startup may execute attacker-planted PowerShell or Winget executables because bare names are used while preserving the working directory | 9/10 |
| 2 | 🟠 HIGH | src/software_manager.py; src/program_uninstaller.py; Win11-SW-Manager.py | software_manager.py:681-719,788-824; program_uninstaller.py:49-89; Win11-SW-Manager.py:7-9 | Imported JSON can supply uninstall commands that run after elevation, and the confirmation does not display the command | 9/10 |
| 3 | 🟡 MEDIUM | src/program_versions.py; src/program_downloads.py | program_versions.py:40-50,282-284; program_downloads.py:156-180 | [Resolved] Installer URLs and redirect destinations allow unauthenticated HTTP downloads | 9/10 |
| 4 | ⚪ LOW | src/program_icons.py | 57-89,250-252 | [Resolved] UNC registry icon paths may trigger outbound SMB authentication before icon extraction | 9/10 |

## Recommendations

### 1. Use trusted executable paths — resolved

For elevated relaunches and subsequent child processes, use absolute paths for PowerShell
and Winget rather than bare executable names. Relaunch from a trusted working directory,
preferably a known system or application directory. This reduces executable-search attacks
and also makes process provenance clearer.

Implemented absolute PowerShell resolution in `src/trusted_executables.py` and trusted
working-directory selection in `src/admin.py`. Winget is resolved through the WindowsApps
alias or an installed Desktop App Installer package directory instead of PATH lookup.

### 2. Prevent imported data from supplying execution commands

Treat JSON imports as display-only inventory. Discard executable, uninstall, and quiet
uninstall fields from imported records, or require a new record to be re-resolved against
the current trusted registry before uninstall. Show the resolved executable or command
in the confirmation and keep shell-free process execution.

### 3. Require HTTPS and verify installer integrity — resolved

Reject HTTP URLs for initial downloads and every redirect. When a trusted publisher
signature or independently obtained digest is available, verify it before presenting the
download as complete or allowing the installer to be launched.

Implemented HTTPS-only URL validation in `is_safe_download_url()`. Initial Winget installer
URLs and final response URLs now reject HTTP and embedded credentials.

### 4. Reject network-backed icon paths — resolved

Do not extract icons from UNC or mapped network paths. Restrict icon handling to existing
local files and consider rejecting reparse points or other paths outside the expected
system/application locations.

Implemented in `is_safe_local_icon_path()`:

- Rejects UNC and Windows device namespace paths.
- Requires an absolute drive-letter path.
- Rejects mapped network drives through `GetDriveTypeW`.
- Rejects extraction unless the normalized path is also a local file.

Regression coverage is provided in `tests/test_program_icons.py`, including a test that
confirms UNC paths bypass both filesystem checks and icon extraction.
