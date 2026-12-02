param(
    [string]$PythonCommand = "python",
    [string]$ReportPath = "",
    [switch]$FailOnIssues
)

$ErrorActionPreference = "Stop"
$projectRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
Set-Location -LiteralPath $projectRoot

$pythonTargets = @(
    (Join-Path $projectRoot "Win11-SW-Manager.py"),
    (Join-Path $projectRoot "src"),
    (Join-Path $projectRoot "tests")
) | Where-Object { Test-Path -LiteralPath $_ }

$results = @()
$issueCount = 0

function Test-PythonModule {
    param([string]$Python, [string]$Module)

    & $Python -c "import $Module" 2>$null
    return $LASTEXITCODE -eq 0
}

function Invoke-NativeLinter {
    param([string]$Name, [bool]$Available, [scriptblock]$Command)

    $started = Get-Date
    if (-not $Available) {
        Write-Host "[$Name] unavailable" -ForegroundColor Yellow
        return [PSCustomObject]@{
            Name = $Name
            Available = $false
            ExitCode = $null
            DurationSeconds = 0
            Output = @()
        }
    }

    try {
        $output = @(& $Command 2>&1)
        $exitCode = $LASTEXITCODE
    }
    catch {
        $output = @($_.Exception.Message)
        $exitCode = 1
    }

    [PSCustomObject]@{
        Name = $Name
        Available = $true
        ExitCode = $exitCode
        DurationSeconds = [Math]::Round(((Get-Date) - $started).TotalSeconds, 2)
        Output = $output
    }
}

function Get-Flake8Issues {
    param([object[]]$Output)

    $issues = @()
    foreach ($line in $Output) {
        $text = [string]$line
        if ($text -match '^(.+?):(\d+):(\d+): ([A-Z]\d+) (.+)$') {
            $issues += [PSCustomObject]@{
                File = $Matches[1]
                Line = [int]$Matches[2]
                Column = [int]$Matches[3]
                Code = $Matches[4]
                Severity = "error"
                Message = $Matches[5]
            }
        }
    }
    return $issues
}

function Get-PylintIssues {
    param([object[]]$Output)

    $jsonText = ($Output | ForEach-Object { [string]$_ }) -join "`n"
    $issues = @()

    try {
        $messages = $jsonText | ConvertFrom-Json
        if ($null -ne $messages) {
            if ($messages -isnot [System.Array]) {
                $messages = @($messages)
            }
            foreach ($message in $messages) {
                $issues += [PSCustomObject]@{
                    File = [string]$message.path
                    Line = [int]$message.line
                    Column = ([int]$message.column + 1)
                    Code = [string]$message.symbol
                    Severity = [string]$message.type
                    Message = [string]$message.message
                }
            }
            return $issues
        }
    }
    catch {
    }

    foreach ($line in $Output) {
        $text = [string]$line
        if ($text -match '^(.+?):(\d+):(\d+): ([A-Z]\d{4}): (.+?) \(([^)]+)\)$') {
            $issues += [PSCustomObject]@{
                File = $Matches[1]
                Line = [int]$Matches[2]
                Column = ([int]$Matches[3] + 1)
                Code = $Matches[6]
                Severity = $Matches[4].Substring(0, 1).ToLowerInvariant()
                Message = $Matches[5]
            }
        }
    }
    return $issues
}

function Get-YamllintIssues {
    param([object[]]$Output)

    $issues = @()
    foreach ($line in $Output) {
        $text = [string]$line
        if ($text -match '^(.+?):(\d+):(\d+): \[(warning|error)\] (.+?) \(([^)]+)\)$') {
            $issues += [PSCustomObject]@{
                File = $Matches[1]
                Line = [int]$Matches[2]
                Column = [int]$Matches[3]
                Code = $Matches[6]
                Severity = $Matches[4]
                Message = $Matches[5]
            }
        }
    }
    return $issues
}

function Get-GitlintIssues {
    param([object[]]$Output)

    $issues = @()
    foreach ($line in $Output) {
        $text = [string]$line
        if ($text -match '^\[(T|B|C|I|M)(\d+)\] (.+)$') {
            $issues += [PSCustomObject]@{
                File = "HEAD"
                Line = 1
                Column = 1
                Code = "$($Matches[1])$($Matches[2])"
                Severity = "error"
                Message = $Matches[3]
            }
        }
        elseif ($text -match '^(\d+): ([TBCIM]\d+) (.+)$') {
            $issues += [PSCustomObject]@{
                File = "HEAD"
                Line = [int]$Matches[1]
                Column = 1
                Code = $Matches[2]
                Severity = "error"
                Message = $Matches[3]
            }
        }
    }
    return $issues
}

function Get-IssueStatistics {
    param([object[]]$Issues)

    return $Issues |
        Group-Object Code |
        Sort-Object Name |
        ForEach-Object {
            [PSCustomObject]@{
                Code = $_.Name
                Count = $_.Count
            }
        }
}

if (-not (Get-Command $PythonCommand -ErrorAction SilentlyContinue)) {
    throw "Python command '$PythonCommand' was not found."
}

Write-Host "`nRunning configured linters in $projectRoot"

$flake8Available = Test-PythonModule -Python $PythonCommand -Module "flake8"
$flake8Raw = Invoke-NativeLinter -Name "Flake8" -Available $flake8Available -Command {
    & $PythonCommand -m flake8 --config (Join-Path $projectRoot ".flake8") @pythonTargets
}
$flake8Issues = if ($flake8Available) { @(Get-Flake8Issues -Output $flake8Raw.Output) } else { @() }
$flake8Raw | Add-Member -NotePropertyName Issues -NotePropertyValue $flake8Issues
$flake8Raw | Add-Member -NotePropertyName Statistics -NotePropertyValue (
    Get-IssueStatistics -Issues $flake8Issues
)
$flake8Raw.PSObject.Properties.Remove("Output")
$results += $flake8Raw

$pylintAvailable = Test-PythonModule -Python $PythonCommand -Module "pylint"
$pylintRaw = Invoke-NativeLinter -Name "Pylint" -Available $pylintAvailable -Command {
    & $PythonCommand -m pylint --rcfile (Join-Path $projectRoot ".pylintrc") --output-format=json @pythonTargets
}
$pylintIssues = if ($pylintAvailable) { @(Get-PylintIssues -Output $pylintRaw.Output) } else { @() }
$pylintRaw | Add-Member -NotePropertyName Issues -NotePropertyValue $pylintIssues
$pylintRaw | Add-Member -NotePropertyName Statistics -NotePropertyValue (
    Get-IssueStatistics -Issues $pylintIssues
)
$pylintRaw.PSObject.Properties.Remove("Output")
$results += $pylintRaw

$yamllintAvailable = Test-PythonModule -Python $PythonCommand -Module "yamllint"
$yamlFiles = @(
    Get-ChildItem -LiteralPath $projectRoot -Recurse -File |
        Where-Object {
            $_.Extension -in ".yml", ".yaml" -and
            $_.FullName -notmatch '[\\/](\.git|\.venv|venv|env|node_modules|build|dist)[\\/]'
        } |
        Select-Object -ExpandProperty FullName
)
$yamllintRaw = Invoke-NativeLinter -Name "yamllint" -Available $yamllintAvailable -Command {
    if ($yamlFiles.Count -eq 0) {
        Write-Output "NO_YAML_FILES"
        $global:LASTEXITCODE = 0
    }
    else {
        & $PythonCommand -m yamllint -c (Join-Path $projectRoot ".yamllint") -f parsable @yamlFiles
    }
}
$yamllintIssues = if ($yamllintAvailable -and $yamlFiles.Count -gt 0) {
    @(Get-YamllintIssues -Output $yamllintRaw.Output)
}
else {
    @()
}
$yamllintRaw | Add-Member -NotePropertyName Issues -NotePropertyValue $yamllintIssues
$yamllintRaw | Add-Member -NotePropertyName Statistics -NotePropertyValue (
    Get-IssueStatistics -Issues $yamllintIssues
)
$yamllintRaw.PSObject.Properties.Remove("Output")
$results += $yamllintRaw

$gitlintAvailable = $null -ne (Get-Command "gitlint" -ErrorAction SilentlyContinue)
$gitlintRaw = Invoke-NativeLinter -Name "gitlint" -Available $gitlintAvailable -Command {
    & gitlint --config (Join-Path $projectRoot ".gitlint")
}
$gitlintIssues = if ($gitlintAvailable) { @(Get-GitlintIssues -Output $gitlintRaw.Output) } else { @() }
$gitlintRaw | Add-Member -NotePropertyName Issues -NotePropertyValue $gitlintIssues
$gitlintRaw | Add-Member -NotePropertyName Statistics -NotePropertyValue (
    Get-IssueStatistics -Issues $gitlintIssues
)
$gitlintRaw.PSObject.Properties.Remove("Output")
$results += $gitlintRaw

foreach ($result in $results) {
    Write-Host ""
    if (-not $result.Available) {
        Write-Host "[$($result.Name)] tool unavailable" -ForegroundColor Yellow
        continue
    }

    if ($result.ExitCode -ne 0) {
        Write-Host (
            "[$($result.Name)] exited with code $($result.ExitCode)"
        ) -ForegroundColor Red
    }

    if ($result.Issues.Count -eq 0) {
        Write-Host "[$($result.Name)] no issues" -ForegroundColor Green
    }
    else {
        Write-Host "[$($result.Name)] $($result.Issues.Count) issue(s)" -ForegroundColor Red
        foreach ($issue in $result.Issues) {
            $location = "{0}:{1}:{2}" -f $issue.File, $issue.Line, $issue.Column
            Write-Host (
                "  {0} [{1}] {2}: {3}" -f
                $location, $issue.Severity, $issue.Code, $issue.Message
            )
        }
    }

    if ($result.Statistics.Count -gt 0) {
        Write-Host "[$($result.Name)] statistics:"
        foreach ($stat in $result.Statistics) {
            Write-Host ("  {0}: {1}" -f $stat.Code, $stat.Count)
        }
    }

    $issueCount += $result.Issues.Count
}

Write-Host ""
Write-Host "=== Issue statistics ==="
Write-Host ("Total: {0}" -f $issueCount)
foreach ($result in $results) {
    $status = if (-not $result.Available) {
        "tool unavailable"
    }
    elseif ($result.ExitCode -ne 0) {
        "$($result.Issues.Count) issue(s), exit code $($result.ExitCode)"
    }
    else {
        "$($result.Issues.Count) issue(s)"
    }
    Write-Host ("{0}: {1}" -f $result.Name, $status)
}

$report = [PSCustomObject]@{
    GeneratedAt = (Get-Date).ToString("o")
    ProjectRoot = $projectRoot
    TotalIssues = $issueCount
    Results = $results
}

if ($ReportPath) {
    $resolvedReportPath = if ([System.IO.Path]::IsPathRooted($ReportPath)) {
        [System.IO.Path]::GetFullPath($ReportPath)
    }
    else {
        [System.IO.Path]::GetFullPath((Join-Path $projectRoot $ReportPath))
    }

    $reportDirectory = Split-Path -Parent $resolvedReportPath
    if (-not (Test-Path -LiteralPath $reportDirectory)) {
        New-Item -ItemType Directory -Path $reportDirectory | Out-Null
    }
    $report | ConvertTo-Json -Depth 8 |
        Set-Content -LiteralPath $resolvedReportPath -Encoding UTF8
    Write-Host ("Report: {0}" -f $resolvedReportPath)
}

if (
    $FailOnIssues -and (
        $issueCount -gt 0 -or
        @(
            $results | Where-Object {
                -not $_.Available -or $_.ExitCode -ne 0
            }
        ).Count -gt 0
    )
) {
    exit 1
}
