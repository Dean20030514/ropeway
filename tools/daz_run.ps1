# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# Run one DAZ Script in an isolated Daz Studio 6 instance and clean up after it.
#
#   pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300]
#        [-Then <check.py>] [-Keep]
#
# The script is copied to work\daz-runs\<time>-<Name>\job.dsa (with job.json next to it) and opened by Daz with
# -instanceName Bx<Name> -noPrompt -noCMSWarning. It finds its folder with getScriptFileName(), writes result.json
# ({"ok": true|false, ...}) and then done.json. With -Then, `python -I <check.py> <run folder>` runs next, while
# Daz is still open and idle (at most 120 s); its output goes to then.txt and a non-zero exit code fails the run.
# Daz is then closed.
#
# Everything that touches the real profile runs in a second copy of this script started outside the Claude app's
# MSIX package (Invoke-CimMethod Win32_Process Create), so %APPDATA% and HKCU are the real ones:
#   - refuses to start while any Daz Studio process runs (it never closes a Daz it did not start);
#   - backs up the real profile files Daz rewrites even from a test instance, compares them afterwards and restores
#     RecentFiles.txt and customactions.dsx when they changed;
#   - removes the instance folder %APPDATA%\DAZ 3D\Studio6 [Bx<Name>] and key HKCU\Software\DAZ\Studio6[Bx<Name>]
#     unless -Keep, and lists any other folder or key under DAZ 3D / Software\DAZ that appeared during the run;
#   - compares what all instances share with the real Daz (the DazScriptServer settings key and token file) and fails
#     the run when they changed, without restoring them (see Get-SharedState);
#   - starts Daz with DBB_MAILBOX set to the job's "mailbox" or <run folder>\mailbox, never the shared one, and
#     DBB_SCRIPTS so that the DazBlenderBridge plugin listens only for a job with "plugin": true (unset for a job with
#     "scripts": "content": the plugin then looks in the content directories); and with
#     DBMCP_MAILBOX (<run folder>\dbmcp-mailbox) and DBMCP_LISTEN=0, so the sibling DazBlenderMCP plugin stays off.
#
# Exit code: 0 = result ok and profile unchanged; 1 = script failed, gave no result, or the profile changed;
# 2 = usage or infrastructure error; 3 = Daz Studio is already running.
param(
    [string]$Script = '',
    [string]$Instance = 'Smoke',
    [string]$Job = '',
    [int]$TimeoutSec = 300,
    [string]$Then = '',
    [switch]$Keep,
    [switch]$Inner,
    [string]$RunDir = '',
    [string]$Python = ''
)
$ErrorActionPreference = 'Stop'
$DazExe = 'C:\Program Files\DAZ 3D\DAZStudio6\DAZStudio.exe'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ProfileFiles = 'RecentFiles.txt', 'customactions.dsx', 'StartupScript.dsa', 'menus.dsx', 'toolbars.dsx'
$RestoreFiles = 'RecentFiles.txt', 'customactions.dsx'

function Get-DazState {
    $root = Join-Path $env:APPDATA 'DAZ 3D'
    $local = Join-Path $env:LOCALAPPDATA 'DAZ 3D'
    $items = @()
    foreach ($r in $root, $local) {
        if (Test-Path -LiteralPath $r) {
            $items += Get-ChildItem -LiteralPath $r -Force | ForEach-Object { "dir: $($_.FullName)" }
        }
    }
    if (Test-Path -LiteralPath 'HKCU:\Software\DAZ') {
        $items += Get-ChildItem -LiteralPath 'HKCU:\Software\DAZ' | ForEach-Object { "key: $($_.Name)" }
    }
    return $items
}

# State every instance shares with the user's real Daz: the DazScriptServer plugin keeps its settings in
# HKCU\Software\DAZ 3D\DazScriptServer and saves them when Daz closes; its API token is a file in ~\.daz3d.
# Compared before and after (read only; the token file by size and time, never its contents).
$SharedKey = 'HKCU:\Software\DAZ 3D\DazScriptServer'
$TokenFile = Join-Path $env:USERPROFILE '.daz3d\dazscriptserver_token.txt'

function Get-SharedState {
    $s = [ordered]@{}
    $s['DazScriptServer settings'] = if (Test-Path -LiteralPath $SharedKey) {
        Get-ItemProperty -LiteralPath $SharedKey | Select-Object * -ExcludeProperty PS* | ConvertTo-Json -Compress
    } else { 'absent' }
    $s['DazScriptServer token file'] = if (Test-Path -LiteralPath $TokenFile) {
        $i = Get-Item -LiteralPath $TokenFile; "$($i.Length) bytes, written $($i.LastWriteTimeUtc.ToString('o'))"
    } else { 'absent' }
    return $s
}

function Invoke-Inner {
    $summary = [ordered]@{ instance = "Bx$Instance"; runDir = $RunDir; started = (Get-Date).ToString('s') }
    $real = Join-Path $env:APPDATA 'DAZ 3D\Studio6'
    $instDir = Join-Path $env:APPDATA "DAZ 3D\Studio6 [Bx$Instance]"
    $instKey = "HKCU:\Software\DAZ\Studio6[Bx$Instance]"
    $backup = Join-Path $RunDir 'backup-real'
    New-Item -ItemType Directory -Force -Path $backup | Out-Null
    $hashes = @{}
    foreach ($n in $ProfileFiles) {
        $p = Join-Path $real $n
        if (Test-Path -LiteralPath $p) {
            Copy-Item -LiteralPath $p -Destination $backup
            $hashes[$n] = (Get-FileHash -LiteralPath $p).Hash
        }
    }
    # a leftover from an earlier failed run would not be a fresh instance
    foreach ($leftover in @($instDir, $instKey)) {
        if (Test-Path -LiteralPath $leftover) {
            Remove-Item -LiteralPath $leftover -Recurse -Force
            $summary["removed leftover $leftover"] = $true
        }
    }
    $before = Get-DazState
    $sharedBefore = Get-SharedState
    $sharedBefore | ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath (Join-Path $backup 'shared-state.json')
    $jobDsa = Join-Path $RunDir 'job.dsa'
    $done = Join-Path $RunDir 'done.json'
    # The DazBlenderBridge plugin and dbb_link.js use $env:DBB_MAILBOX: a test Daz never listens on, or takes
    # requests from, the user's shared mailbox. The job's "mailbox" when it names one, else <run folder>\mailbox.
    $jobData = Get-Content -Raw -LiteralPath (Join-Path $RunDir 'job.json') | ConvertFrom-Json
    $env:DBB_MAILBOX = if ($jobData.mailbox) { $jobData.mailbox } else { Join-Path $RunDir 'mailbox' }
    $summary.mailbox = $env:DBB_MAILBOX
    # The plugin (when installed) listens only while it finds Load from Blender.dsa, and DBB_SCRIPTS overrides where
    # it looks: the repository's scripts for a job with "plugin": true, else a folder that does not exist, so it stays
    # silent and the job's own steps take every request. A job with "scripts": "content" leaves DBB_SCRIPTS unset: the
    # plugin and its menu items then look in the content directories, as for a user (plan item 11).
    if ($jobData.scripts -eq 'content') {
        Remove-Item Env:DBB_SCRIPTS -ErrorAction SilentlyContinue
        $summary.pluginScripts = 'content directories'
    } else {
        $env:DBB_SCRIPTS = if ($jobData.plugin) { Join-Path $RepoRoot 'daz\Scripts\DazBlenderBridge' } else { Join-Path $RunDir 'no-plugin' }
        $summary.pluginScripts = $env:DBB_SCRIPTS
    }
    # The sibling DazBlenderMCP's plugin (dsp_DazBlenderMCP.dll, when installed) honours these two: a scratch mailbox
    # of this run instead of the user's (%USERPROFILE%\.dazblendermcp\mailbox), and no listening at all (no presence,
    # no claims, no listener), so a test instance here never answers the user's MCP calls.
    $env:DBMCP_MAILBOX = Join-Path $RunDir 'dbmcp-mailbox'
    $env:DBMCP_LISTEN = '0'
    $summary.dbmcpMailbox = $env:DBMCP_MAILBOX
    $p = Start-Process -FilePath $DazExe -PassThru -ArgumentList @(
        '-instanceName', "Bx$Instance", '-noPrompt', '-noCMSWarning', "`"$jobDsa`"")
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $log = Join-Path $instDir 'log.txt'
    $ended = $null
    while ((Get-Date) -lt $deadline -and -not $p.HasExited -and -not (Test-Path -LiteralPath $done)) {
        Start-Sleep -Milliseconds 500
        # Daz logs "Script executed ..." when job.dsa returns, also after an error: stop waiting soon after that
        if (-not $ended -and (Test-Path -LiteralPath $log)) {
            $hit = Get-Content -LiteralPath $log -Tail 40 -ErrorAction SilentlyContinue |
                Where-Object { $_ -match 'job\.dsa' -and $_ -match 'Script executed|rror' } | Select-Object -Last 1
            if ($hit) { $ended = Get-Date; $summary.scriptLogLine = "$hit".Trim() }
        }
        if ($ended -and ((Get-Date) - $ended).TotalSeconds -gt 5) { break }
    }
    $summary.doneSeen = Test-Path -LiteralPath $done
    $summary.dazExitedByItself = $p.HasExited
    $summary.scriptSeconds = [math]::Round(((Get-Date) - [datetime]$summary.started).TotalSeconds, 1)
    if ($Then -and $summary.doneSeen -and -not $p.HasExited) {
        $out = Join-Path $RunDir 'then.txt'
        $err = Join-Path $RunDir 'then-stderr.txt'
        $t = Start-Process -FilePath $Python -ArgumentList @('-I', "`"$Then`"", "`"$RunDir`"") -PassThru -NoNewWindow `
            -RedirectStandardOutput $out -RedirectStandardError $err
        $null = $t.Handle  # without this, ExitCode stays empty after WaitForExit(ms)
        if ($t.WaitForExit(120000)) { $summary.thenExit = $t.ExitCode } else { $t.Kill(); $summary.thenExit = 'killed after 120 s' }
    } elseif ($Then) {
        $summary.thenExit = 'not run: no done.json or Daz exited'
    }
    if (-not $p.HasExited) {
        $null = $p.CloseMainWindow()
        if (-not $p.WaitForExit(90000)) { $p.Kill(); $summary.closed = 'killed after 90 s' } else { $summary.closed = 'CloseMainWindow' }
    }
    Start-Sleep -Seconds 2
    Copy-Item -LiteralPath (Join-Path $instDir 'log.txt') -Destination (Join-Path $RunDir 'daz-log.txt') -ErrorAction SilentlyContinue
    $profileState = [ordered]@{}
    foreach ($n in $ProfileFiles) {
        $p2 = Join-Path $real $n
        $now = if (Test-Path -LiteralPath $p2) { (Get-FileHash -LiteralPath $p2).Hash } else { $null }
        $same = $now -eq $hashes[$n]
        $state = if ($same) { 'unchanged' } else { 'changed' }
        if (-not $same -and $RestoreFiles -contains $n -and $hashes.ContainsKey($n)) {
            Copy-Item -LiteralPath (Join-Path $backup $n) -Destination $p2 -Force
            $state = if ((Get-FileHash -LiteralPath $p2).Hash -eq $hashes[$n]) { 'changed, restored' } else { 'changed, restore FAILED' }
        }
        $profileState[$n] = $state
    }
    # not restored automatically: changing the user's registry needs their approval
    $sharedAfter = Get-SharedState
    foreach ($k in $sharedBefore.Keys) {
        if ($sharedAfter[$k] -eq $sharedBefore[$k]) { $profileState[$k] = 'unchanged' }
        else { $profileState[$k] = 'changed'; $summary["$k before"] = $sharedBefore[$k]; $summary["$k after"] = $sharedAfter[$k] }
    }
    $summary.realProfile = $profileState
    $after = Get-DazState
    $summary.instanceCreated = @($after | Where-Object { $_.Contains("Studio6 [Bx$Instance]") -or $_.Contains("Studio6[Bx$Instance]") })
    if (-not $Keep) {
        foreach ($item in @($instDir, $instKey)) {
            if (Test-Path -LiteralPath $item) { Remove-Item -LiteralPath $item -Recurse -Force }
        }
        $summary.instanceRemoved = -not ((Test-Path -LiteralPath $instDir) -or (Test-Path -LiteralPath $instKey))
    }
    $summary.newItems = @($after | Where-Object {
            $before -notcontains $_ -and -not $_.Contains("Studio6 [Bx$Instance]") -and -not $_.Contains("Studio6[Bx$Instance]") })
    $summary.leftAfterCleanup = @(Get-DazState | Where-Object { $_.Contains('Studio6 [Bx') -or $_.Contains('Studio6[Bx') })
    $summary.finished = (Get-Date).ToString('s')
    $summary | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 -LiteralPath (Join-Path $RunDir 'summary.json')
}

if ($Inner) {
    try { Invoke-Inner } catch {
        @{ innerError = "$_"; at = "$($_.InvocationInfo.PositionMessage)" } | ConvertTo-Json |
            Set-Content -Encoding utf8 -LiteralPath (Join-Path $RunDir 'summary.json')
    }
    exit 0
}

# ---- outer part: runs wherever it is called from ----
if (-not $Script -or -not (Test-Path -LiteralPath $Script)) {
    Write-Output 'usage: pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300] [-Then <check.py>] [-Keep]'
    exit 2
}
if ($Instance -notmatch '^[A-Za-z0-9]+$') { Write-Output "Instance must be letters and digits: $Instance"; exit 2 }
if ($Then) {
    if (-not (Test-Path -LiteralPath $Then)) { Write-Output "no such file: $Then"; exit 2 }
    $Then = (Resolve-Path -LiteralPath $Then).Path
    $Python = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $Python) { Write-Output 'python not found on PATH (needed for -Then)'; exit 2 }
}
$running = @(Get-Process -Name DAZStudio -ErrorAction SilentlyContinue)
if ($running.Count) {
    Write-Output "Daz Studio is running (pid $($running.Id -join ', ')): close it first. This driver never closes a Daz it did not start."
    exit 3
}
$RunDir = Join-Path $RepoRoot ("work\daz-runs\" + (Get-Date).ToString('yyyyMMdd-HHmmss') + "-$Instance")
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
Copy-Item -LiteralPath $Script -Destination (Join-Path $RunDir 'job.dsa')
# the jobs' shared helpers (readJob, step, finish), loaded with require() from the run folder
Copy-Item -LiteralPath (Join-Path $RepoRoot 'tests\daz\harness.js') -Destination (Join-Path $RunDir 'harness.js')
# job.json: { repoRoot } plus the -Job file's fields (ASCII JSON, as DzFile reads text as Latin-1)
$jobData = if ($Job) { Get-Content -LiteralPath $Job -Raw | ConvertFrom-Json -AsHashtable } else { @{} }
$jobData['repoRoot'] = $RepoRoot.Replace('\', '/')
$jobData | ConvertTo-Json -Depth 20 -EscapeHandling EscapeNonAscii | Set-Content -Encoding ascii -LiteralPath (Join-Path $RunDir 'job.json')

$pwsh = (Get-Process -Id $PID).Path
$cmd = "`"$pwsh`" -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Inner -RunDir `"$RunDir`" -Instance $Instance -TimeoutSec $TimeoutSec"
if ($Keep) { $cmd += ' -Keep' }
if ($Then) { $cmd += " -Then `"$Then`" -Python `"$Python`"" }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $RepoRoot }
if ($r.ReturnValue -ne 0) { Write-Output "Win32_Process.Create returned $($r.ReturnValue)"; exit 2 }
$runner = Get-Process -Id $r.ProcessId -ErrorAction SilentlyContinue
if ($runner -and -not $runner.WaitForExit(($TimeoutSec + 180) * 1000)) {
    Write-Output "outside-package runner (pid $($r.ProcessId)) still running after $($TimeoutSec + 180) s; Daz may still be open"
    exit 2
}
$summaryPath = Join-Path $RunDir 'summary.json'
if (-not (Test-Path -LiteralPath $summaryPath)) { Write-Output "no summary.json in $RunDir"; exit 2 }
$summary = Get-Content -Raw -LiteralPath $summaryPath | ConvertFrom-Json
Write-Output "run folder: $RunDir"
Write-Output (Get-Content -Raw -LiteralPath $summaryPath)
if ($summary.innerError) { exit 2 }
$resultPath = Join-Path $RunDir 'result.json'
$ok = $false
if (Test-Path -LiteralPath $resultPath) {
    $text = Get-Content -Raw -LiteralPath $resultPath
    Write-Output "result.json:"
    Write-Output $text
    try { $ok = ($text | ConvertFrom-Json).ok -eq $true } catch { Write-Output "result.json is not JSON: $_" }
} else {
    Write-Output 'no result.json; last lines of the Daz log:'
    Get-Content -LiteralPath (Join-Path $RunDir 'daz-log.txt') -Tail 30 -ErrorAction SilentlyContinue
}
$thenOk = $true
if ($Then) {
    $thenOk = $summary.thenExit -is [long] -and $summary.thenExit -eq 0
    Write-Output "then.txt (exit $($summary.thenExit)):"
    Get-Content -LiteralPath (Join-Path $RunDir 'then.txt') -ErrorAction SilentlyContinue
    Get-Content -LiteralPath (Join-Path $RunDir 'then-stderr.txt') -Tail 20 -ErrorAction SilentlyContinue
}
$profileOk = -not (@($summary.realProfile.PSObject.Properties.Value) | Where-Object { $_ -ne 'unchanged' -and $_ -ne 'changed, restored' })
$cleanOk = $Keep -or ($summary.instanceRemoved -and -not @($summary.leftAfterCleanup).Count)
if (-not $profileOk) { Write-Output 'real profile changed and was not restored: see summary.json and backup-real' }
if (-not $cleanOk) { Write-Output 'instance folder or key left behind: see summary.json' }
if ($ok -and $thenOk -and $profileOk -and $cleanOk) { exit 0 } else { exit 1 }
