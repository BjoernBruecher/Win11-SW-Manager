param(
    [string]$Version,

    [string]$PythonCommand = "python"
)

$ErrorActionPreference = "Stop"
$projectRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$versionFile = Join-Path $projectRoot "src\version.py"
$readmeFile = Join-Path $projectRoot "README.md"
$lintScript = Join-Path $projectRoot "run-linters.ps1"
$buildScript = Join-Path $projectRoot "build_exe.ps1"
$distDirectory = Join-Path $projectRoot "dist"
$executablePath = Join-Path $projectRoot "dist\Win11-SW-Manager.exe"
$checksumPath = "$executablePath.sha256"

$originalVersionContent = [System.IO.File]::ReadAllText($versionFile)
if (
    $originalVersionContent -notmatch
    '(?m)^APP_VERSION = "(\d+)\.(\d+)\.(\d+)\.(\d+)"\r?$'
) {
    throw "Could not read the current four-part APP_VERSION from $versionFile"
}
$currentMajor = [int]$Matches[1]
$currentMinor = [int]$Matches[2]
$currentPatch = [int]$Matches[3]
$currentCommit = [int]$Matches[4]

if (-not (Test-Path -LiteralPath $readmeFile -PathType Leaf)) {
    throw "README file not found: $readmeFile"
}
$originalReadmeContent = [System.IO.File]::ReadAllText($readmeFile)
if (
    $originalReadmeContent -notmatch
    '(?m)^\[!\[Latest Release[^\r\n]*'
) {
    throw "Could not find the Latest Release badge in $readmeFile"
}
$currentVersion = "$currentMajor.$currentMinor.$currentPatch.$currentCommit"
Write-Host "Current version: $currentVersion"

foreach ($component in @(
    $currentMajor,
    $currentMinor,
    $currentPatch,
    $currentCommit
)) {
    if ($component -lt 0 -or $component -gt 65535) {
        throw "The current APP_VERSION contains a component outside the Windows file-version range 0-65535."
    }
}

if ([string]::IsNullOrWhiteSpace($Version)) {
    $Version = Read-Host "Enter release version (three numbers, for example 1.2.3)"
}
$Version = $Version.Trim()

if ($Version -notmatch '^(\d+)\.(\d+)\.(\d+)$') {
    throw "Version must contain exactly three dot-separated numbers, for example 1.2.3."
}

$releaseMajor = [int]$Matches[1]
$releaseMinor = [int]$Matches[2]
$releasePatch = [int]$Matches[3]

foreach ($component in @(
    $releaseMajor,
    $releaseMinor,
    $releasePatch
)) {
    if ($component -lt 0 -or $component -gt 65535) {
        throw "Release version components must be between 0 and 65535."
    }
}
$currentPrefix = @($currentMajor, $currentMinor, $currentPatch)
$releasePrefix = @($releaseMajor, $releaseMinor, $releasePatch)

for ($index = 0; $index -lt 3; $index++) {
    if ($releasePrefix[$index] -lt $currentPrefix[$index]) {
        throw "Release version $Version is lower than the current version prefix $($currentPrefix -join '.')."
    }
    if ($releasePrefix[$index] -gt $currentPrefix[$index]) {
        break
    }
}

foreach ($command in @("git", "gh", $PythonCommand)) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
        throw "Required command '$command' was not found."
    }
}

if (-not (Test-Path -LiteralPath $versionFile -PathType Leaf)) {
    throw "Application version file not found: $versionFile"
}

if (-not (Test-Path -LiteralPath $buildScript -PathType Leaf)) {
    throw "Build script not found: $buildScript"
}

if (-not (Test-Path -LiteralPath $lintScript -PathType Leaf)) {
    throw "Lint script not found: $lintScript"
}

Push-Location -LiteralPath $projectRoot
try {
    $repositoryRoot = (& git rev-parse --show-toplevel).Trim()
    if (
        $LASTEXITCODE -ne 0 -or
        [System.IO.Path]::GetFullPath($repositoryRoot) -ne $projectRoot
    ) {
        throw "The release script must run from the root of a Git repository."
    }

    $worktreeStatus = & git status --porcelain
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read Git worktree status."
    }
    if ($worktreeStatus) {
        throw "Commit or stash all existing changes before creating a release."
    }

    $securityReviewFile = Join-Path $projectRoot "SECURITY-REVIEW.md"
    if (-not (Test-Path -LiteralPath $securityReviewFile -PathType Leaf)) {
        throw "Security review is required. Create SECURITY-REVIEW.md before creating a release."
    }

    $securityReviewContent = [System.IO.File]::ReadAllText($securityReviewFile)
    if ($securityReviewContent -notmatch '(?m)^Review status: approved\r?$') {
        throw "Security review is not approved. Resolve confirmed findings and update SECURITY-REVIEW.md."
    }

    if (
        $securityReviewContent -notmatch
        '(?m)^Reviewed commit: ([0-9a-f]{40})\r?$'
    ) {
        throw "SECURITY-REVIEW.md must contain a 40-character Reviewed commit SHA."
    }
    $reviewedCommit = $Matches[1]
    $headCommit = (& git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not determine the current Git commit for the security-review gate."
    }
    $parentCommit = (& git rev-parse HEAD^).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not determine the parent Git commit for the security-review gate."
    }
    if ($reviewedCommit -ne $headCommit -and $reviewedCommit -ne $parentCommit) {
        throw "The security review is stale. Re-run it against HEAD or the direct parent commit."
    }

    Write-Host "Running linters before release build..."
    $powerShellExecutableName = if ($PSVersionTable.PSEdition -eq "Core") {
        "pwsh.exe"
    }
    else {
        "powershell.exe"
    }
    $powerShellExecutable = Join-Path $PSHOME $powerShellExecutableName
    if (-not (Test-Path -LiteralPath $powerShellExecutable -PathType Leaf)) {
        throw "PowerShell executable not found: $powerShellExecutable"
    }
    & $powerShellExecutable -NoProfile -File $lintScript `
        -PythonCommand $PythonCommand -FailOnIssues
    if ($LASTEXITCODE -ne 0) {
        throw "Lint checks failed. Fix all reported issues before creating a release."
    }

    $currentBranchOutput = & git branch --show-current
    if ($LASTEXITCODE -ne 0) {
        throw "Could not determine the current Git branch."
    }
    $currentBranch = ""
    if ($null -ne $currentBranchOutput) {
        $currentBranch = $currentBranchOutput.Trim()
    }

    $defaultBranchRef = & git symbolic-ref --short refs/remotes/origin/HEAD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($defaultBranchRef)) {
        throw "Could not determine origin's default branch. Set origin/HEAD to the default branch and retry."
    }
    $defaultBranchRef = $defaultBranchRef.Trim()
    if ($defaultBranchRef -notmatch '^origin/(.+)$') {
        throw "Unexpected origin default branch reference: $defaultBranchRef"
    }
    $defaultBranch = $Matches[1]

    if ([string]::IsNullOrWhiteSpace($currentBranch)) {
        throw "HEAD is detached. Check out the default branch '$defaultBranch' before creating a release."
    }
    if ($currentBranch -ne $defaultBranch) {
        throw "Run the release from the default branch '$defaultBranch'; the current branch is '$currentBranch'."
    }

    $currentCommitCount = (& git rev-list --count HEAD).Trim()
    if (
        $LASTEXITCODE -ne 0 -or
        $currentCommitCount -notmatch '^\d+$'
    ) {
        throw "Could not determine the current Git commit count."
    }
    $commitNumber = [long]$currentCommitCount + 1
    $appVersion = "$releaseMajor.$releaseMinor.$releasePatch.$commitNumber"
    $tag = "v$appVersion"

    $existingTag = & git tag --list $tag
    if ($LASTEXITCODE -ne 0) {
        throw "Could not check whether tag '$tag' already exists."
    }
    if ($existingTag) {
        throw "Release tag '$tag' already exists."
    }

    & gh auth status
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI authentication is required. Run 'gh auth login' first."
    }

    $updatedVersionContent = $originalVersionContent -replace `
        '(?m)^APP_VERSION = "[^"]+"\r?$',
        "APP_VERSION = `"$appVersion`""
    $updatedVersionContent = [regex]::Replace(
        $updatedVersionContent,
        "\r\n|\r|\n",
        "`r`n"
    )
    $badgePattern = '(?m)^\[!\[Latest Release\]\(https://img\.shields\.io/badge/Latest%20Release-v\d+\.\d+\.\d+\.\d+-blue\)\]\(https://github\.com/BjoernBruecher/Win11-SW-Manager/releases/latest\)\r?$'
    if ([regex]::Matches($originalReadmeContent, $badgePattern).Count -ne 1) {
        throw "Could not find exactly one static release badge in $readmeFile."
    }
    $updatedReadmeContent = [regex]::Replace(
        $originalReadmeContent,
        $badgePattern,
        "[![Latest Release](https://img.shields.io/badge/Latest%20Release-v$appVersion-blue)](https://github.com/BjoernBruecher/Win11-SW-Manager/releases/latest)"
    )
    $utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
    try {
        [System.IO.File]::WriteAllText(
            $versionFile,
            $updatedVersionContent,
            $utf8WithoutBom
        )
        [System.IO.File]::WriteAllText(
            $readmeFile,
            $updatedReadmeContent,
            $utf8WithoutBom
        )
    }
    catch {
        [System.IO.File]::WriteAllText(
            $versionFile,
            $originalVersionContent,
            $utf8WithoutBom
        )
        [System.IO.File]::WriteAllText(
            $readmeFile,
            $originalReadmeContent,
            $utf8WithoutBom
        )
        throw
    }

    & git add -- "src/version.py" "README.md"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not stage the application version and README badge changes."
    }

    & git commit -m "Release $tag"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not commit the application version and README badge changes."
    }

    $releasedCommitCount = (& git rev-list --count HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not verify the release commit count."
    }
    if ([long]$releasedCommitCount -ne $commitNumber) {
        throw "The release commit count changed unexpectedly; version $appVersion does not match HEAD."
    }

    & git push origin $currentBranch
    if ($LASTEXITCODE -ne 0) {
        throw "Could not push release source commit $tag to origin/$currentBranch; the executable has not been built."
    }

    if (-not (Test-Path -LiteralPath $distDirectory -PathType Container)) {
        New-Item -ItemType Directory -Path $distDirectory -Force | Out-Null
    }
    $distDirectoryItem = Get-Item -LiteralPath $distDirectory -Force
    if ($distDirectoryItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Refusing to clear the dist directory because it is a reparse point: $distDirectory"
    }

    Write-Host "Clearing existing release artifacts from dist..."
    $distItems = @(Get-ChildItem -LiteralPath $distDirectory -Force)
    $distDirectoryItem = Get-Item -LiteralPath $distDirectory -Force
    if ($distDirectoryItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Refusing to clear the dist directory because it became a reparse point: $distDirectory"
    }

    foreach ($distItem in $distItems) {
        $distDirectoryItem = Get-Item -LiteralPath $distDirectory -Force
        if ($distDirectoryItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to clear the dist directory because it became a reparse point: $distDirectory"
        }

        $currentDistItem = Get-Item -LiteralPath $distItem.FullName -Force
        if ($currentDistItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to clear a reparse point in the dist directory: $($currentDistItem.FullName)"
        }
        if ($currentDistItem.PSIsContainer) {
            throw "Refusing to recursively clear a directory in dist: $($currentDistItem.FullName)"
        }

        Remove-Item -LiteralPath $currentDistItem.FullName -Force
    }
    $remainingDistItems = @(Get-ChildItem -LiteralPath $distDirectory -Force)
    if ($remainingDistItems.Count -ne 0) {
        throw "Could not empty the dist directory before building: $distDirectory"
    }
    Write-Host "Verified dist directory is empty."

    & $buildScript -PythonCommand $PythonCommand
    if ($LASTEXITCODE -ne 0) {
        throw "Executable build failed after release source commit $tag."
    }
    if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf)) {
        throw "Build completed without producing $executablePath."
    }
    $sha256 = (Get-FileHash -LiteralPath $executablePath -Algorithm SHA256).Hash.ToLowerInvariant()
    $checksumContent = "$sha256  Win11-SW-Manager.exe$([Environment]::NewLine)"
    [System.IO.File]::WriteAllText(
        $checksumPath,
        $checksumContent,
        $utf8WithoutBom
    )

    & git tag -a $tag -m "Release $tag"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create release tag '$tag'."
    }

    & git push origin $tag
    if ($LASTEXITCODE -ne 0) {
        throw "Could not push release tag '$tag' to origin."
    }

    & gh release create $tag $executablePath $checksumPath --title "Win11-SW-Manager $tag" --generate-notes
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub release creation failed. The local version commit and pushed tag remain."
    }

    Write-Host "Published GitHub release $tag with $executablePath"
    Write-Host "SHA-256: $sha256"
}
finally {
    Pop-Location
}
