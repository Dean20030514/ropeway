# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# Plan item 1 acceptance: Claude Code calls this server through a temporary MCP config.
# Touches no user or project MCP configuration (--mcp-config plus --strict-mcp-config), starts the fake app
# (tests/fakeapp.py) on a temporary mailbox, runs one `claude -p` (a small amount of Claude usage), and cleans up.
# Usage: pwsh -NoProfile -File tools\claude_code_check.ps1 [-App daz|blender]
# Exit code 0 = Claude Code called get_app_info and the fake app answered.
param([ValidateSet('daz', 'blender')][string]$App = 'daz')
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path -replace '\\', '/'
$python = (Get-Command python).Source -replace '\\', '/'
# dbmcp.exe (plan item 30): DBMCP_EXE, else the debug build tools/check.py makes
$exe = if ($env:DBMCP_EXE) { $env:DBMCP_EXE } else { "$repo/build/rust/debug/dbmcp.exe" }
$exe = $exe -replace '\\', '/'
if (-not (Test-Path $exe)) { Write-Output "no dbmcp.exe at ${exe}: run cargo build -j 4 in rust\"; exit 2 }
$root = Join-Path $env:TEMP ('dbmcp-claude-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $root | Out-Null
$rootFwd = $root -replace '\\', '/'
$stop = Join-Path $root 'stop'
$config = Join-Path $root 'mcp.json'
$name = "dbmcp-$App"
@{ mcpServers = @{ $name = @{ command = $exe; args = @('serve', '--app', $App, '--mailbox', $rootFwd) } } } |
    ConvertTo-Json -Depth 5 | Set-Content -Path $config -Encoding utf8NoBOM
$fakeArgs = @('-I', "$repo/tests/fakeapp.py", '--app', $App, '--root', $rootFwd, '--stop-file', ($stop -replace '\\', '/'),
    '--max-seconds', '240')
$fake = Start-Process -FilePath $python -ArgumentList $fakeArgs -PassThru -WindowStyle Hidden
$exit = 1
try {
    Start-Sleep -Milliseconds 800
    $prompt = "Call the get_app_info tool of the $name MCP server exactly once. Then answer with one line: the values " +
        'of its "app" and "pid" fields, and nothing else.'
    $out = & claude -p $prompt --mcp-config $config --strict-mcp-config --allowedTools "mcp__$($name)__get_app_info" `
        --output-format json 2>&1
    $json = ($out | Where-Object { $_ -is [string] -and $_.TrimStart().StartsWith('{') }) -join "`n"
    if (-not $json) { $out | Select-Object -Last 20; throw 'claude printed no JSON result' }
    $r = $json | ConvertFrom-Json
    "claude result: $($r.result)"
    if (-not $r.is_error -and "$($r.result)" -match [regex]::Escape("$($fake.Id)")) {
        "PASS: Claude Code reached the fake app (pid $($fake.Id)) through the server"
        $exit = 0
    } else {
        "FAIL: expected the fake app's pid $($fake.Id) in the answer"
    }
} finally {
    New-Item -ItemType File -Path $stop -Force | Out-Null
    $fake.WaitForExit(10000) | Out-Null
    $left = @(Get-ChildItem -Path $root -Recurse -File | Where-Object { $_.Name -notin @('stop', 'mcp.json') })
    "mailbox leftovers: $($left.Count)"
    Remove-Item -Recurse -Force $root
}
exit $exit
