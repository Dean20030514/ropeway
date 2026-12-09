# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# Run one DAZ Script in an isolated Daz Studio 6 instance (Mc<Name>) with the DazBlenderMCP plugin listening on a
# scratch mailbox, optionally check it from outside while it runs, and clean up after it.
#
#   pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300]
#        [-Then <check.py>] [-ThenTimeoutSec 300] [-ThenAtStart] [-Prompts] [-NoListen] [-RepoScripts] [-ScriptsFolder <folder>]
#        [-BridgeScripts <folder>] [-Keep]
#
# Adapted from DazBlenderBridge tools/daz_run.ps1 (same author, GPL-3.0-or-later). The script is copied to
# work\daz-runs\<time>-<Name>\job.dsa (with job.json next to it) and opened by Daz with -instanceName Mc<Name>
# -noPrompt -noCMSWarning. It finds its folder with getScriptFileName(), writes result.json ({"ok": true|false, ...})
# and then done.json. With -Then, `python -I <check.py> <run folder>` runs next while Daz is still open (at most
# -ThenTimeoutSec); its output goes to then.txt and a non-zero exit code fails the run. Daz is then closed.
# -ThenAtStart starts the check right after Daz instead (it waits for what it needs itself). -Prompts leaves out
# -noPrompt, so dialogs can open; a fresh instance may then show the Improvement Program consent prompt, which is the
# user's choice: nothing here answers it, and Daz is closed (or killed after 90 s) with it open.
#
# The DazBlenderMCP plugin (installed dsp_DazBlenderMCP.dll) listens on <run folder>\dbmcp-mailbox (DBMCP_MAILBOX),
# never the user's mailbox; -NoListen sets DBMCP_LISTEN=0 instead (protocol/SPEC.md D1). -RepoScripts sets
# DBMCP_SCRIPTS to daz\plugin\scripts, so the repository's tool script runs instead of the DLL's built-in copy;
# -ScriptsFolder sets it to that folder instead (a check that swaps the script between calls: tests/daz/accept_item24.py).
# The DazBlenderBridge plugin gets a scratch DBB_MAILBOX and a missing DBB_SCRIPTS, so it stays silent;
# -BridgeScripts sets DBB_SCRIPTS to that folder instead (DazBlenderBridge's Daz scripts, for export_to_blender).
#
# Everything that touches the real profile runs in a second copy of this script started outside the Claude app's
# MSIX package (Invoke-CimMethod Win32_Process Create), so %APPDATA% and HKCU are the real ones:
#   - refuses to start while any Daz Studio process runs (it never closes a Daz it did not start);
#   - backs up the real profile files Daz rewrites even from a test instance, compares them afterwards and restores
#     RecentFiles.txt and customactions.dsx when they changed;
#   - removes the instance folder %APPDATA%\DAZ 3D\Studio6 [Mc<Name>] and key HKCU\Software\DAZ\Studio6[Mc<Name>]
#     unless -Keep, and lists any other folder or key under DAZ 3D / Software\DAZ that appeared during the run;
#   - compares what all instances share with the real Daz (the DazScriptServer settings key and token file) and fails
#     the run when they changed, without restoring them (never reads the token itself);
#   - writes Daz's process id to daz.pid in the run folder, for the -Then check.
#
# Exit code: 0 = result ok and profile unchanged; 1 = script failed, gave no result, or the profile changed;
# 2 = usage or infrastructure error; 3 = Daz Studio is already running.
param(
    [string]$Script = '',
    [string]$Instance = 'Smoke',
    [string]$Job = '',
    [int]$TimeoutSec = 300,
    [string]$Then = '',
    [int]$ThenTimeoutSec = 300,
    [switch]$ThenAtStart,
    [switch]$Prompts,
    [switch]$NoListen,
    [switch]$RepoScripts,
    [string]$ScriptsFolder = '',
    [string]$BridgeScripts = '',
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
    $summary = [ordered]@{ instance = "Mc$Instance"; runDir = $RunDir; started = (Get-Date).ToString('s') }
    $real = Join-Path $env:APPDATA 'DAZ 3D\Studio6'
    $instDir = Join-Path $env:APPDATA "DAZ 3D\Studio6 [Mc$Instance]"
    $instKey = "HKCU:\Software\DAZ\Studio6[Mc$Instance]"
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
    # this repository's plugin: a scratch mailbox of this run, never the user's (%USERPROFILE%\.dazblendermcp\mailbox)
    $env:DBMCP_MAILBOX = Join-Path $RunDir 'dbmcp-mailbox'
    if ($NoListen) { $env:DBMCP_LISTEN = '0' } else { Remove-Item Env:DBMCP_LISTEN -ErrorAction SilentlyContinue }
    if ($ScriptsFolder) { $env:DBMCP_SCRIPTS = $ScriptsFolder }
    elseif ($RepoScripts) { $env:DBMCP_SCRIPTS = Join-Path $RepoRoot 'daz\plugin\scripts' }
    else { Remove-Item Env:DBMCP_SCRIPTS -ErrorAction SilentlyContinue }
    # the sibling DazBlenderBridge's plugin (installed): off the user's one-click-send mailbox, and silent unless
    # -BridgeScripts gives it its scripts
    $env:DBB_MAILBOX = Join-Path $RunDir 'dbb-mailbox'
    $env:DBB_SCRIPTS = if ($BridgeScripts) { $BridgeScripts } else { Join-Path $RunDir 'no-dbb-scripts' }
    $summary.dbbScripts = $env:DBB_SCRIPTS
    $summary.dbmcpMailbox = $env:DBMCP_MAILBOX
    $summary.dbmcpListen = if ($NoListen) { '0' } else { 'unset' }
    $summary.dbmcpScripts = if ($ScriptsFolder -or $RepoScripts) { $env:DBMCP_SCRIPTS } else { 'built in' }
    $dazArgs = @('-instanceName', "Mc$Instance", '-noCMSWarning', "`"$jobDsa`"")
    if (-not $Prompts) { $dazArgs = @('-noPrompt') + $dazArgs }
    $summary.prompts = [bool]$Prompts
    $p = Start-Process -FilePath $DazExe -PassThru -ArgumentList $dazArgs
    Set-Content -Encoding ascii -LiteralPath (Join-Path $RunDir 'daz.pid') -Value $p.Id
    $summary.dazPid = $p.Id
    $t = $null
    $thenStarted = $null
    $thenArgs = @{
        FilePath = $Python; ArgumentList = @('-I', "`"$Then`"", "`"$RunDir`""); PassThru = $true; NoNewWindow = $true
        RedirectStandardOutput = (Join-Path $RunDir 'then.txt'); RedirectStandardError = (Join-Path $RunDir 'then-stderr.txt')
    }
    if ($Then -and $ThenAtStart) {
        $thenStarted = Get-Date
        $t = Start-Process @thenArgs
        $null = $t.Handle  # without this, ExitCode stays empty after WaitForExit(ms)
    }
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
    if ($Then -and -not $t -and $summary.doneSeen -and -not $p.HasExited) {
        $thenStarted = Get-Date
        $t = Start-Process @thenArgs
        $null = $t.Handle
    }
    if ($t) {
        $left = [math]::Max(1, $ThenTimeoutSec - ((Get-Date) - $thenStarted).TotalSeconds)
        if ($t.WaitForExit([int]($left * 1000))) { $summary.thenExit = $t.ExitCode }
        else { $t.Kill(); $summary.thenExit = "killed after $ThenTimeoutSec s" }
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
    $summary.instanceCreated = @($after | Where-Object { $_.Contains("Studio6 [Mc$Instance]") -or $_.Contains("Studio6[Mc$Instance]") })
    if (-not $Keep) {
        foreach ($item in @($instDir, $instKey)) {
            if (Test-Path -LiteralPath $item) { Remove-Item -LiteralPath $item -Recurse -Force }
        }
        $summary.instanceRemoved = -not ((Test-Path -LiteralPath $instDir) -or (Test-Path -LiteralPath $instKey))
    }
    $summary.newItems = @($after | Where-Object {
            $before -notcontains $_ -and -not $_.Contains("Studio6 [Mc$Instance]") -and -not $_.Contains("Studio6[Mc$Instance]") })
    $summary.leftAfterCleanup = @(Get-DazState | Where-Object { $_.Contains("Studio6 [Mc$Instance]") -or $_.Contains("Studio6[Mc$Instance]") })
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
    Write-Output 'usage: pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300] [-Then <check.py>] [-ThenTimeoutSec 300] [-ThenAtStart] [-Prompts] [-NoListen] [-RepoScripts] [-ScriptsFolder <folder>] [-BridgeScripts <folder>] [-Keep]'
    exit 2
}
if ($Instance -notmatch '^[A-Za-z0-9]+$') { Write-Output "Instance must be letters and digits: $Instance"; exit 2 }
if ($BridgeScripts) {
    if (-not (Test-Path -LiteralPath $BridgeScripts -PathType Container)) { Write-Output "no such folder: $BridgeScripts"; exit 2 }
    $BridgeScripts = (Resolve-Path -LiteralPath $BridgeScripts).Path
}
if ($Then) {
    if (-not (Test-Path -LiteralPath $Then)) { Write-Output "no such file: $Then"; exit 2 }
    $Then = (Resolve-Path -LiteralPath $Then).Path
}
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($Then -and -not $Python) { Write-Output 'python not found on PATH (needed for -Then)'; exit 2 }
$running = @(Get-Process -Name DAZStudio -ErrorAction SilentlyContinue)
if ($running.Count) {
    Write-Output "Daz Studio is running (pid $($running.Id -join ', ')): close it first. This driver never closes a Daz it did not start."
    exit 3
}
$RunDir = Join-Path $RepoRoot ("work\daz-runs\" + (Get-Date).ToString('yyyyMMdd-HHmmss') + "-$Instance")
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
Copy-Item -LiteralPath $Script -Destination (Join-Path $RunDir 'job.dsa')
# job.json: { repoRoot } plus the -Job file's fields (ASCII JSON, as DzFile reads text as Latin-1)
$jobData = if ($Job) { Get-Content -LiteralPath $Job -Raw | ConvertFrom-Json -AsHashtable } else { @{} }
$jobData['repoRoot'] = $RepoRoot.Replace('\', '/')
$jobData | ConvertTo-Json -Depth 20 -EscapeHandling EscapeNonAscii | Set-Content -Encoding ascii -LiteralPath (Join-Path $RunDir 'job.json')

$pwsh = (Get-Process -Id $PID).Path
$cmd = "`"$pwsh`" -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Inner -RunDir `"$RunDir`" -Instance $Instance -TimeoutSec $TimeoutSec -ThenTimeoutSec $ThenTimeoutSec"
if ($Keep) { $cmd += ' -Keep' }
if ($NoListen) { $cmd += ' -NoListen' }
if ($ThenAtStart) { $cmd += ' -ThenAtStart' }
if ($Prompts) { $cmd += ' -Prompts' }
if ($RepoScripts) { $cmd += ' -RepoScripts' }
if ($ScriptsFolder) { $cmd += " -ScriptsFolder `"$ScriptsFolder`"" }
if ($BridgeScripts) { $cmd += " -BridgeScripts `"$BridgeScripts`"" }
if ($Then) { $cmd += " -Then `"$Then`" -Python `"$Python`"" }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $RepoRoot }
if ($r.ReturnValue -ne 0) { Write-Output "Win32_Process.Create returned $($r.ReturnValue)"; exit 2 }
$runner = Get-Process -Id $r.ProcessId -ErrorAction SilentlyContinue
if ($runner -and -not $runner.WaitForExit(($TimeoutSec + $ThenTimeoutSec + 180) * 1000)) {
    Write-Output "outside-package runner (pid $($r.ProcessId)) still running; Daz may still be open"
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
