# Win11-SW-Manager

[![Latest Release](https://img.shields.io/badge/Latest%20Release-v0.9.14.55-blue)](https://github.com/BjoernBruecher/Win11-SW-Manager/releases/latest)

A small Windows utility for overview and management of installed applications and device drivers on Windows 11.

## Download

[Download the latest application](https://github.com/BjoernBruecher/Win11-SW-Manager/releases/latest/download/Win11-SW-Manager.exe)
or download its [SHA-256 checksum](https://github.com/BjoernBruecher/Win11-SW-Manager/releases/latest/download/Win11-SW-Manager.exe.sha256)
from the same release.

To verify a downloaded executable in PowerShell:

```powershell
$expected = ((Get-Content .\Win11-SW-Manager.exe.sha256 -Raw).Trim() -split '\s+')[0]
$actual = (Get-FileHash .\Win11-SW-Manager.exe -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "SHA-256 checksum mismatch" }
```

## Overview

This project reads installed applications from the Windows registry and installed Plug and Play device drivers from Windows, displaying them in separate GUI tabs. It allows you to:

- View installed applications in the **Applications** tab and device drivers in the **Drivers** tab
- Search for programs by name or vendor
- Sort by any table column by clicking its heading
- View the program name, version, publisher, installation date, and estimated size
- Check GitHub for newer application releases and open the latest release from the version footer
- Check the latest available version for catalog-matched programs using winget
- See a green "Latest" indicator for programs already at the latest version
- Download selected update installers to the Downloads folder, with at most two downloads at a time
- See each program's icon when Windows provides one
- Select multiple entries
- Show the main window before the initial system scan and populate the table afterward
- See the live number of selected programs marked for uninstall
- Track progress while reading and updating the program list and checking latest application versions
- Track successful uninstallations and remaining programs with a red percentage bar in the main window footer
- Export the program list as JSON
- Import a previously exported JSON file
- Uninstall selected programs with per-program confirmation and safety checks; the uninstall button is disabled until a program or driver is selected, and there is no batch-wide confirmation dialog
- Remove selected third-party driver packages with per-driver confirmation; Windows is not instructed to force removal of a package that is in use
- Allow only one application instance across Windows sessions
- Select German (DE), English (US), French (FR), or Italian (IT) using the radio buttons
- Show the application icon in the window and packaged executable, for use on shortcuts
- Show the application version in the lower-left corner of the window
- Request administrator privileges at startup
- Adapt the initial window height to the available screen space so the version and copyright notice are visible

## Screenshot

![Windows 11 Software Manager](assets/screenshot.png)

## Features

- Lists all installed applications from:
  - `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
  - `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall`
  - `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
- Lists installed Plug and Play drivers from the Windows `Win32_PnPSignedDriver` inventory
- Offers official update-check links for Intel, NVIDIA, AMD, Microsoft, Surface, Realtek, HP, ASUS, Dell, Cisco, Lenovo, Sierra Wireless, Synaptics, ELAN, Wacom, Dolby, CrowdStrike, Fingerprint Cards, and Palo Alto Networks driver rows
- Allows driver package removal for OEM `oem*.inf` packages; inbox drivers are listed but cannot be removed through the application
- Real-time filtering through the search field
- Total count of visible and available programs
- A modern dark dashboard with a rounded search field, cards, and table panels, plus pill-shaped controls
- Registry-provided app icons with a built-in fallback
- Safety mechanisms during uninstallation:
  - Prevents automatic execution of MSI/silent uninstallation commands without verification
  - Blocks script-based commands such as `.bat`, `.cmd`, `.ps1`, and `.vbs` for security reasons
  - Displays warnings and confirmation prompts

## Requirements

- Windows 11 (or a compatible Windows system with the same registry structure)
- Python 3.9+
- Tkinter (usually included with Python installations)
- PyInstaller (only required to build the executable)

## Run the application

1. Install Python if it is not already available.
2. Clone the repository or download the files.
3. Run the following command in a terminal:

```bash
python Win11-SW-Manager.py
```

Windows displays a User Account Control (UAC) prompt at startup. The
application starts only after administrator permission is granted; canceling
the prompt exits without opening the application.

## Build a standalone executable

Install PyInstaller and run the PowerShell build script:

```powershell
python -m pip install pyinstaller
.\build_exe.ps1
```

The script builds a single-file, windowed executable at
`dist\Win11-SW-Manager.exe`. You can select a different Python executable with
`.\build_exe.ps1 -PythonCommand C:\Path\To\python.exe`.
The executable includes the application icon, which Windows can also use for
shortcuts to the program. The build script adds Windows file properties from
`src\version.py`, including file and product versions, description, language,
copyright, and original filename. Windows prompts for administrator permission whenever
the executable starts.

## Run configured linters

Run all available linters that have repository configuration files:

```powershell
.\run-linters.ps1
```

The script runs Flake8, Pylint, yamllint, and gitlint. It prints every issue,
then prints issue totals and code statistics. Tool-specific config files are
used automatically.

Generate a JSON report and return a failing exit code when issues are found:

```powershell
.\run-linters.ps1 -ReportPath lint-report.json -FailOnIssues
```

## Create a release

The application version is defined in `src/version.py`. From a clean checkout
of the repository's default branch, after committing all other changes, perform
and approve the repository security review recorded in `SECURITY-REVIEW.md`.
The release script rejects stale or blocked security reviews before linting or
building. Then create and publish a release with:

```powershell
.\release.ps1 -Version 1.0.0
```

The supplied version must contain exactly three dot-separated numbers, for
example `1.0.0`. The script prints the current version as a reference and
rejects a lower or malformed version prefix. If `-Version` is omitted, the
script prompts for it. The script sets the fourth number to the total Git
commit count at the release commit, updates the README release badge, and
commits and pushes both changes to the default branch before building the
executable. Before building, it clears the `dist` directory and verifies that
it is empty; it stops rather than recursively deleting directories or reparse
points. After a successful build, it calculates the executable's SHA-256
checksum, creates and pushes the matching tag, and publishes a GitHub release
with the executable and checksum file attached. It requires Git, PyInstaller,
GitHub CLI (`gh`), and an authenticated GitHub CLI session.

## Usage notes

- Create a current backup of your system before using this program, especially before uninstalling software.
- The application uses the Windows registry and the uninstall strings of installed applications.
- On Windows startup, the interface selects the supported language matching the first language in the user's Windows language list. If it is unsupported or unavailable, English (US) is selected; the radio buttons can be used to change it.
- Version status uses the configured winget sources and exact application-name matching. Matching programs at their latest version show a green **Latest** indicator; programs with an available update show an orange, clickable **↑ latest-version** value in the table. After an update installer downloads successfully, its version is shown in blue under **Update status**. Select one or more updateable programs to download their installers to the Downloads folder; no more than two downloads run at the same time. The GUI shows byte-level transfer progress with a centered percentage when the server provides the download size, and an animated progress bar when it does not. Downloaded installers are not run automatically. Unmatched programs remain blank. Version lookup runs in the background, and installed programs still load if winget or its sources are unavailable. Winget source agreements must already be accepted; the application does not accept them automatically.
- Winget may send installed application names to its configured sources during lookup.
- Driver update links open the relevant official support page for supported driver vendors. The vendor pages determine whether a newer driver applies; the application does not guess a latest version or install driver updates.
- The interface translations are stored in UTF-8 JSON files under `src/locales/`. Keep the keys and `{placeholders}` consistent between languages.
- Import and export dialogs suggest a JSON filename in the currently selected language.
- Installation dates and estimated sizes are read from the registry when available. Size values are estimates reported by each installer.
- Some programs may require administrator rights to uninstall successfully.
- Multi-program uninstall progress is shown as a red bar with a centered percentage in the main window footer, without a separate progress window.
- Each selected program prompts for confirmation immediately before its uninstall; there is no batch-wide confirmation dialog. Unsafe or script-based uninstall commands are not executed automatically.

## Troubleshooting winget source issues

### 1. Accept the source agreements

Open PowerShell or Windows Terminal. Administrator privileges are normally not
required.

Run:

```powershell
winget source update --accept-source-agreements
```

This accepts the agreements for winget's package sources and updates them.

### 2. Check whether it worked

Run:

```powershell
winget source list
```

You should see sources such as:

- `msstore`
- `winget`

Then run:

```powershell
winget upgrade
```

If it lists available updates, winget is working.

If you still get an error, reset the default sources and update them again:

```powershell
winget source reset --force
winget source update --accept-source-agreements
```

Then run `winget upgrade` again.

> **Important:** Accepting source agreements means agreeing to the terms for
> accessing repositories such as Microsoft's Store catalog and the community
> package repository. This is different from accepting individual software
> licenses.

## Project structure

```text
Win11-SW-Manager/
├── README.md
├── CLAUDE.md
├── assets/
│   ├── program.ico
│   └── screenshot.png
├── .github/
│   └── skills/
│       ├── windows-software-manager/
│       │   └── SKILL.md
│       ├── rounded-gui/
│       │   └── SKILL.md
│       ├── update-readme-screenshot/
│       │   └── SKILL.md
│       ├── security-review/
│       │   └── SKILL.md
│       └── git-commit-message/
│           └── SKILL.md
├── build_exe.ps1
├── release.ps1
├── Win11-SW-Manager.py
├── src/
│   ├── __init__.py
│   ├── version.py
│   ├── software_manager.py
│   ├── software_manager_view.py
│   ├── program_repository.py
│   ├── program_uninstaller.py
│   ├── program_icons.py
│   ├── single_instance.py
│   ├── localization.py
│   ├── rounded_widgets.py
│   └── locales/
│       ├── de.json
│       ├── us.json
│       ├── fr.json
│       └── it.json
└── <locale-specific JSON filename>   (generated during export)
```

## Architecture

```mermaid
flowchart TD
    User[User] --> Launcher[Win11-SW-Manager.py]
    Launcher --> Controller[src/software_manager.py]
    Controller --> View[src/software_manager_view.py]
    Controller --> Repository[src/program_repository.py]
    Controller --> Icons[src/program_icons.py]
    Controller --> Uninstaller[src/program_uninstaller.py]
    Repository --> Registry[Windows Registry]
    Icons --> Shell[Windows Shell and GDI]
    Uninstaller --> Processes[Uninstall processes]
    View <-->|Import and export| JSON[JSON files]
```

The root launcher starts the controller. The controller coordinates the Tkinter
view with registry, icon, and uninstall services in `src/`.

## Example: export to JSON

Once the app is running, the complete list can be saved as a JSON file. That file can then be imported again in another session to reuse the list.

## License

This project is licensed under the GNU Affero General Public License v3.0
(AGPL-3.0). See [LICENSE](LICENSE) for the full license text.

Copyright (C) 2026 Bjoern Bruecher.
