<#
.SYNOPSIS
    herdr-comm.ps1 - unified cross-pane messenger. ONE script shared by the claude and agy skills.
.DESCRIPTION
    Sends a direct prompt to another agent pane in herdr and collects the reply from that pane.
    - Picks the target from live `herdr agent list` data (kind, status, cwd). Never sends to a
      pane that is working/blocked; waits for one to become idle/done or picks another idle pane.
    - Only panes of the target PROJECT: a pane whose cwd has another git top level (a linked
      worktree, another repo opened in a tab of the same workspace) is skipped (-AnyProject to allow).
    - Lease in herdr itself: pane token xw_lease=<sender pane> (TTL) while a run prepares, sends and
      collects; xw_last=<sender pane> (TTL -SessionIdleMinutes) after it. Every agent sees them in
      `herdr agent list` (tokens), raw senders included. A pane leased by another sender counts as busy.
      Ranking prefers an idle, fresh pane over one that is in someone else's conversation.
    - -PaneId is a preference: if that pane is busy, another idle pane of the same project is used,
      unless -NoClear (follow-up needs that context) or -StrictPane.
    - Never sends esc. Sends ctrl+u only after the target is confirmed idle/done.
    - Auto /clear (user-approved): first contact with a terminal, or idle > SessionIdleMinutes.
    - Adds provenance header + unique reply marker "[REPLY <arrow> <me> #<id>]" ... "[END]".
    - Reads the reply between the marker and [END]; waits until status is idle twice in a row.
    - Quota detection only when no reply marker exists and only in the last lines of the pane.
    - Prompt can come from -Prompt, -PromptFile (safe for multi-line / special chars) or -Query.
    - claude/agy targets: sets -Model/-Effort via /model + /effort (auto = sonnet/medium for claude,
      flash/medium for agy on a fresh context; keep on follow-up) and restores settings.json, which
      those commands would overwrite.
    Exit codes: 0 ok | 1 error | 2 no target | 3 target blocked | 4 timeout (partial) | 5 no marker
                | 6 every pane tried was out of quota
    -JsonOutput: stdout carries only one JSON object; progress lines go to stderr.
.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File herdr-comm.ps1 -Workspace api -PromptFile C:\tmp\ask.txt
.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File herdr-comm.ps1 -PaneId w5:p2 -Prompt "..." -NoClear
.EXAMPLE
    ... -Workspace api -Prompt "..." -DryRun      # show which pane would be used, send nothing
#>
[CmdletBinding()]
param(
    [string]$Query,
    [string]$Workspace,
    [string]$PaneId,
    [string]$AgentKind = 'auto',
    [string]$FromPane,
    [string]$Prompt,
    [string]$PromptFile,
    [ValidateSet('agy', 'claude', 'codex', 'none')][string]$PreferKind = 'agy',
    # Model/effort for claude or agy targets (see skill subagent-model-routing). auto = sonnet/medium
    # (claude) or flash/medium (agy) on a fresh (/clear-ed) context, keep on a follow-up.
    [ValidateSet('auto', 'keep', 'haiku', 'sonnet', 'opus', 'fable', 'flash_lite', 'flash', 'pro', 'neon', 'carbon', 'hydrogen')][string]$Model = 'auto',
    [ValidateSet('auto', 'keep', 'low', 'medium', 'high', 'xhigh', 'max')][string]$Effort = 'auto',
    [switch]$NoClear,
    [switch]$ForceClear,
    [switch]$StrictPane,
    [switch]$AnyProject,
    [int]$SessionIdleMinutes = 30,
    [int]$TimeoutSec = 300,
    [int]$WaitBusySec = 600,
    [switch]$NoSanitize,
    [switch]$DryRun,
    [switch]$JsonOutput
)

$ErrorActionPreference = 'Stop'
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}

$ARROW = [string][char]0x2192
$ScriptDir = $PSScriptRoot
$StateDir = Join-Path $env:USERPROFILE '.claude\herdr-xw'
$StateFile = Join-Path $StateDir 'state.json'
# "agent is busy" UI hints in the last lines of a pane: spinner (braille block U+2800..U+28FF), esc to cancel/interrupt...
$BusyRegex = '(?i)(esc to (cancel|interrupt)|[' + [char]0x2800 + '-' + [char]0x28FF + ']|thinking\.\.\.|running command)'
$QuotaRegex ='(?i)(RESOURCE_EXHAUSTED|ResourceExhausted|quota exceeded|exceeded your current quota|rate limit (reached|exceeded)|too many requests|model capacity exhausted|exhausted your model capacity)'

# ---------------------------------------------------------------- helpers
# -JsonOutput: stdout must carry only the JSON object (Write-Host lands on stdout under -File).
function Say([string]$m, [string]$color = 'Gray') {
    if ($JsonOutput) { [Console]::Error.WriteLine($m) } else { Write-Host $m -ForegroundColor $color }
}

function Fail([string]$m, [int]$code) {
    if ($JsonOutput) {
        [pscustomobject]@{ status = 'error'; code = $code; message = $m } | ConvertTo-Json -Depth 4
    } else {
        Write-Host "[herdr-comm] ERROR: $m" -ForegroundColor Red
    }
    if ($script:ClaimPane) { Release-Claim }
    exit $code
}

# Windows PowerShell 5.1 (and pwsh in 'Legacy' argument mode) does not escape embedded double quotes
# for native executables. pwsh 7.3+ in its default 'Windows'/'Standard' mode escapes them itself, so
# escaping here too would deliver \" to the peer.
function Test-NeedNativeEscape {
    if ($PSVersionTable.PSVersion -lt [version]'7.3') { return $true }
    $mode = Get-Variable -Name PSNativeCommandArgumentPassing -ValueOnly -ErrorAction SilentlyContinue
    return ([string]$mode -eq 'Legacy')
}
$script:NeedNativeEscape = Test-NeedNativeEscape
function ConvertTo-NativeArg([string]$s) {
    if (-not $script:NeedNativeEscape) { return $s }
    $t = [regex]::Replace($s, '(\\*)"', '$1$1\"')
    $t = [regex]::Replace($t, '(\\+)$', '$1$1')
    return $t
}

# herdr prints its JSON errors on stderr; capture stdout+stderr together so callers can inspect them.
function Invoke-HerdrRaw([string[]]$HerdrArgs) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = & herdr @HerdrArgs 2>&1 | ForEach-Object { $_.ToString() } | Out-String }
    finally { $ErrorActionPreference = $prev }
    return $out
}

function Invoke-HerdrJson([string[]]$HerdrArgs) {
    $out = & herdr @HerdrArgs | Out-String
    try { return ($out | ConvertFrom-Json) } catch { return $null }
}

function Get-Agents {
    $j = Invoke-HerdrJson @('agent', 'list')
    if (-not $j -or -not $j.result) { Fail 'Cannot talk to herdr server (herdr agent list failed). Is herdr running?' 1 }
    return @($j.result.agents)
}

function Get-AgentByPane([string]$pane) {
    return (Get-Agents | Where-Object { $_.pane_id -eq $pane } | Select-Object -First 1)
}

function Read-Pane([string]$pane, [int]$lines) {
    return (& herdr agent read $pane --source recent-unwrapped --lines $lines | Out-String)
}

function Wait-Available([string]$pane, [int]$sec) {
    $end = (Get-Date).AddSeconds($sec)
    while ((Get-Date) -lt $end) {
        $a = Get-AgentByPane $pane
        if ($a -and ($a.agent_status -in 'idle', 'done')) { return $true }
        Start-Sleep -Milliseconds 700
    }
    return $false
}

# ---------------------------------------------------------------- state (persistent, not %TEMP%)
function Get-State {
    $s = $null
    if (Test-Path $StateFile) {
        try { $s = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}
    }
    if (-not $s) { $s = [pscustomobject]@{} }
    foreach ($k in 'touched', 'last_target', 'quota') {
        if (-not $s.PSObject.Properties[$k]) { $s | Add-Member -NotePropertyName $k -NotePropertyValue ([pscustomobject]@{}) }
    }
    return $s
}
function Set-Key($obj, [string]$name, $value) { $obj | Add-Member -NotePropertyName $name -NotePropertyValue $value -Force }
# Read-modify-write under a mutex so parallel herdr-comm runs do not lose each other's updates.
function Update-State([scriptblock]$Mutate) {
    $mtx = New-Object System.Threading.Mutex($false, 'herdr-comm-state')
    $held = $false
    try {
        try { $held = $mtx.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { Say 'WARNING: state lock busy for 15 s; state.json not updated this time.' 'Yellow'; $script:StateWritten = $false; return }
        $s = Get-State
        & $Mutate $s
        Remove-StaleState $s
        Save-State $s
        $script:StateWritten = $true
    } finally {
        if ($held) { $mtx.ReleaseMutex() }
        $mtx.Dispose()
    }
}
function Save-State($s) {
    try {
        New-Item -ItemType Directory -Force $StateDir | Out-Null
        $s | ConvertTo-Json -Depth 6 | Set-Content $StateFile -Encoding UTF8
    } catch {}
}
function ConvertTo-UtcDate($v) {
    if ($v -is [DateTime]) { return $v.ToUniversalTime() }
    return [DateTime]::Parse([string]$v, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime()
}
function Get-AgeMinutes($v) {
    try { return ([DateTime]::UtcNow - (ConvertTo-UtcDate $v)).TotalMinutes } catch { return [double]::MaxValue }
}
# Drop entries older than 7 days (and the old lease/used maps, now herdr pane tokens) so state.json
# does not grow forever.
function Remove-StaleState($s) {
    foreach ($k in 'lease', 'used') { if ($s.PSObject.Properties[$k]) { $s.PSObject.Properties.Remove($k) } }
    foreach ($p in @($s.touched.PSObject.Properties)) {
        if ((Get-AgeMinutes $p.Value) -gt 10080) { $s.touched.PSObject.Properties.Remove($p.Name) }
    }
}
function Test-AgyQuotaExhausted($state) {
    $p = $state.quota.PSObject.Properties['agy_exhausted_at']
    if (-not $p) { return $false }
    try { return (([DateTime]::UtcNow - (ConvertTo-UtcDate $p.Value)).TotalMinutes -lt 10) } catch { return $false }
}

# Key for the "touched" map: terminal_id survives pane renumbering; fall back to the pane id when
# herdr does not report it, so the key is never empty (empty would /clear on every send).
function Get-TouchKey($agent) {
    $t = [string]$agent.terminal_id
    if (-not [string]::IsNullOrWhiteSpace($t)) { return $t }
    return 'pane:' + [string]$agent.pane_id
}
# "First contact" is per sender: a pane another sender talked to is someone else's conversation,
# so our first message to it still gets /clear.
function Get-ContactKey($agent) { return ($SelfPane + '>' + (Get-TouchKey $agent)) }

# Lease lives in herdr as pane tokens (display metadata with TTL), so every agent sees it in
# `herdr agent list` / `herdr agent get` under "tokens", including agents that prompt raw:
#   xw_lease = sender pane while it prepares/sends/collects (TTL TimeoutSec + 5 min, cleared at the end)
#   xw_last  = sender pane that talked to the pane last (TTL SessionIdleMinutes): its conversation
$LeaseSource = 'herdr-comm'
function Get-PaneToken($agent, [string]$name) {
    if (-not $agent -or -not $agent.tokens) { return '' }
    $p = $agent.tokens.PSObject.Properties[$name]
    if ($p) { return [string]$p.Value } else { return '' }
}
# Value = "<sender pane>#<run id>": a second run from the same pane (subagent, background call)
# must also see the pane as busy. Raw senders write just their pane id.
# ($LeaseValue is set right after $SelfPane is known, in "self + workspace resolution")
function Test-LeasedByOther($agent) {
    $by = Get-PaneToken $agent 'xw_lease'
    return ($by -and $by -ne $LeaseValue)
}
function Set-PaneToken([string]$pane, [string]$name, [string]$value, [int]$ttlMs) {
    $out = Invoke-HerdrRaw @('pane', 'report-metadata', $pane, '--source', $LeaseSource, '--token', "$name=$value", '--ttl-ms', [string]$ttlMs)
    return ($out -notmatch '"error"')
}
$script:ClaimPane = $null
# Check-and-set under a machine-wide mutex (herdr tokens have no compare-and-set). A raw sender that
# sets the token without the mutex is caught by the read-back after the write.
function Request-Claim($agent) {
    $pane = [string]$agent.pane_id
    $ttl = [Math]::Min(86400000, ($TimeoutSec + 300) * 1000)
    $mtx = New-Object System.Threading.Mutex($false, 'herdr-comm-lease')
    $held = $false
    try {
        try { $held = $mtx.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { return $false }
        $fresh = Get-AgentByPane $pane
        if (-not $fresh -or (Test-LeasedByOther $fresh)) { return $false }
        if (-not (Set-PaneToken $pane 'xw_lease' $LeaseValue $ttl)) {
            Say "WARNING: could not set the lease token on $pane (old herdr?); sending without a lease." 'Yellow'
            return $true
        }
        $script:ClaimPane = $pane
    } finally {
        if ($held) { $mtx.ReleaseMutex() }
        $mtx.Dispose()
    }
    Start-Sleep -Milliseconds 300
    $check = Get-PaneToken (Get-AgentByPane $pane) 'xw_lease'
    if ($check -and $check -ne $LeaseValue) { $script:ClaimPane = $null; return $false }
    return $true
}
function Release-Claim {
    $pane = $script:ClaimPane
    $script:ClaimPane = $null
    if (-not $pane) { return }
    if ((Get-PaneToken (Get-AgentByPane $pane) 'xw_lease') -eq $LeaseValue) {
        Invoke-HerdrRaw @('pane', 'report-metadata', $pane, '--source', $LeaseSource, '--clear-token', 'xw_lease') | Out-Null
    }
}

# ---------------------------------------------------------------- reply parsing
function Trim-Chrome([string]$text) {
    $l = New-Object System.Collections.ArrayList
    foreach ($x in ($text -split "\r?\n")) { [void]$l.Add($x) }
    while ($l.Count -gt 0) {
        $t = ([string]$l[$l.Count - 1]).Trim()
        $isChrome = ($t -eq '') -or
            ($t -match '^[\u2500-\u257F\s>\u276F\-=_|]+$') -or
            (($t.Length -le 90) -and ($t -match '(?i)(for shortcuts|esc to cancel|shift\+tab|bypass permissions|auto-compact|Gemini [0-9.]+|ctrl\+[a-z] to)'))
        if ($isChrome) { $l.RemoveAt($l.Count - 1) } else { break }
    }
    return ($l -join "`n")
}

function Find-Reply([string]$text, [string]$marker) {
    $lines = $text -split "\r?\n"
    # marker must be alone on its line (optional bullet/markup around it): the prompt echo has it inline.
    $pat = '^[^\w\[\]]{0,8}' + [regex]::Escape($marker) + '[^\w]{0,6}$'
    $endPat = '^[^\w\[\]]{0,8}\[END\][^\w]{0,6}$'
    $start = -1
    for ($i = $lines.Count - 1; $i -ge 0; $i--) {
        if ($lines[$i].Trim() -match $pat) { $start = $i; break }
    }
    if ($start -lt 0) { return @{ Found = $false; Ended = $false; Body = '' } }
    $body = New-Object System.Collections.ArrayList
    $ended = $false
    for ($j = $start + 1; $j -lt $lines.Count; $j++) {
        if ($lines[$j].Trim() -match $endPat) { $ended = $true; break }
        [void]$body.Add($lines[$j])
    }
    $b = ($body -join "`n")
    if (-not $ended) { $b = Trim-Chrome $b }
    return @{ Found = $true; Ended = $ended; Body = $b.Trim() }
}

# ---------------------------------------------------------------- self + workspace resolution
$agentsNow = Get-Agents
$wsJson = Invoke-HerdrJson @('workspace', 'list')
$workspaces = if ($wsJson -and $wsJson.result) { @($wsJson.result.workspaces) } else { @() }

# Own identity must be certain: never guess from focus (prompting yourself deadlocks the pane).
$SelfPane = if ($FromPane) { $FromPane } else { $env:HERDR_PANE_ID }
if (-not $SelfPane) { Fail 'Cannot determine own pane: HERDR_PANE_ID is empty. Pass -FromPane wN:pM (see: herdr pane current).' 1 }
$SelfWs = $SelfPane.Split(':')[0]
$LeaseValue = $SelfPane + '#' + ([guid]::NewGuid().ToString('N').Substring(0, 6))
$selfEntry = $agentsNow | Where-Object { $_.pane_id -eq $SelfPane } | Select-Object -First 1
$SelfKind = if ($selfEntry) { [string]$selfEntry.agent } else { 'shell' }
$SelfCwd = if ($selfEntry -and $selfEntry.cwd) { [string]$selfEntry.cwd } else { (Get-Location).Path }
$SelfProject = try { Split-Path -Leaf $SelfCwd } catch { '' }
if ([string]::IsNullOrWhiteSpace($SelfProject)) { $SelfProject = $SelfCwd }

# ---------------------------------------------------------------- project of a pane
function ConvertTo-NormPath([string]$p) {
    if ([string]::IsNullOrWhiteSpace($p)) { return '' }
    $p = ($p -replace '^\\\\\?\\', '') -replace '/', '\'
    return $p.TrimEnd('\').ToLowerInvariant()
}
function Get-NameKey([string]$s) { return (([string]$s).ToLowerInvariant() -replace '[-_ .]', '') }
# Project of a pane = git top level of its cwd, so a linked worktree or a nested repo counts as a
# different project from the main checkout. Not a git folder (or git unavailable): the cwd itself.
$script:RootCache = @{}
function Get-ProjectRoot([string]$cwd) {
    $n = ConvertTo-NormPath $cwd
    if (-not $n) { return '' }
    if ($script:RootCache.ContainsKey($n)) { return $script:RootCache[$n] }
    $root = $n
    $prev = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $top = & git -C $n rev-parse --show-toplevel 2>$null | Select-Object -First 1
        if ($LASTEXITCODE -eq 0 -and $top) { $root = ConvertTo-NormPath ([string]$top); $script:GitKnown[$n] = $true }
    } catch {} finally { $ErrorActionPreference = $prev }
    $script:RootCache[$n] = $root
    return $root
}
$script:GitKnown = @{}
# Same project = same git top level. When git could not answer for the pane (not a repo, git missing,
# dubious ownership), a cwd inside the target folder also counts.
function Test-SameProject($a) {
    $cwd = ConvertTo-NormPath ([string]$a.cwd)
    if ((Get-ProjectRoot $cwd) -eq $TargetRoot) { return $true }
    return ((-not $script:GitKnown.ContainsKey($cwd)) -and $cwd.StartsWith($TargetRoot + '\'))
}
function Get-LeafName([string]$path) { try { return (Split-Path -Leaf $path) } catch { return '' } }

# Returns @{ Ws = <workspace>; Root = <project root when the text named a pane's folder, else ''> }
function Find-WorkspaceByText([string]$text) {
    $t = $text.ToLower(); $tc = ($t -replace '[-_ ]', '')
    $best = $null; $bestRoot = ''; $bestScore = 0
    foreach ($ws in $workspaces) {
        $names = @(@{ Name = [string]$ws.label; Root = '' })
        foreach ($a in @($agentsNow | Where-Object { $_.workspace_id -eq $ws.workspace_id -and -not [string]::IsNullOrWhiteSpace([string]$_.cwd) })) {
            $names += @{ Name = (Get-LeafName ([string]$a.cwd)); Root = (Get-ProjectRoot ([string]$a.cwd)) }
        }
        foreach ($e in $names) {
            $n = $e.Name
            if ([string]::IsNullOrWhiteSpace($n)) { continue }
            $nl = ([string]$n).ToLower(); $nc = ($nl -replace '[-_ ]', '')
            $score = 0
            if ($nl.Length -gt 1 -and $t.Contains($nl)) { $score = $nl.Length * 2 }
            elseif ($nc.Length -gt 2 -and $tc.Contains($nc)) { $score = $nc.Length * 2 }
            # same score: a folder name beats the label (it pins the project, not just the workspace)
            if ($score -gt $bestScore -or ($score -gt 0 -and $score -eq $bestScore -and $e.Root -and -not $bestRoot -and $best -eq $ws)) {
                $bestScore = $score; $best = $ws; $bestRoot = $e.Root
            }
        }
    }
    if (-not $best) { return $null }
    return @{ Ws = $best; Root = $bestRoot }
}

# The project a workspace is "about": its checkout (herdr worktree info), else the pane whose folder
# is named like the label, else the first pane of its first tab. Other tabs may hold other projects.
function Get-WorkspaceHomeRoot([string]$wsId) {
    $ws = $workspaces | Where-Object { $_.workspace_id -eq $wsId } | Select-Object -First 1
    if ($ws -and $ws.worktree -and $ws.worktree.checkout_path) { return (Get-ProjectRoot ([string]$ws.worktree.checkout_path)) }
    $inWs = @($agentsNow | Where-Object { $_.workspace_id -eq $wsId -and -not [string]::IsNullOrWhiteSpace([string]$_.cwd) })
    if ($inWs.Count -eq 0) { return '' }
    if ($ws -and $ws.label) {
        $lk = Get-NameKey $ws.label
        foreach ($a in $inWs) {
            $r = Get-ProjectRoot ([string]$a.cwd)
            if ((Get-NameKey (Get-LeafName $r)) -eq $lk -or (Get-NameKey (Get-LeafName ([string]$a.cwd))) -eq $lk) { return $r }
        }
    }
    # tab ids are not always numeric (w4:tA): order by the tab number herdr shows
    $tabNo = @{}
    $tl = Invoke-HerdrJson @('tab', 'list')
    if ($tl -and $tl.result) { foreach ($t in @($tl.result.tabs)) { $tabNo[[string]$t.tab_id] = [int]$t.number } }
    $first = $inWs | Sort-Object @{ Expression = { $k = [string]$_.tab_id; if ($tabNo.ContainsKey($k)) { $tabNo[$k] } else { [int]::MaxValue } } }, pane_id | Select-Object -First 1
    return (Get-ProjectRoot ([string]$first.cwd))
}

$WantKind = $AgentKind
$NoClearEffective = [bool]$NoClear
$Body = $Prompt
if ($PromptFile) {
    if (-not (Test-Path $PromptFile)) { Fail "PromptFile not found: $PromptFile" 1 }
    $Body = (Get-Content $PromptFile -Raw -Encoding UTF8).Trim()
}

$WsId = $null
$TargetRoot = ''
if ($PaneId) {
    $WsId = $PaneId.Split(':')[0]
    $pe = $agentsNow | Where-Object { $_.pane_id -eq $PaneId } | Select-Object -First 1
    if ($pe) { $TargetRoot = Get-ProjectRoot ([string]$pe.cwd) }
} elseif ($Workspace) {
    $m = $workspaces | Where-Object { $_.workspace_id -eq $Workspace -or $_.label -eq $Workspace } | Select-Object -First 1
    if ($m) { $WsId = $m.workspace_id }
    else {
        $f = Find-WorkspaceByText $Workspace
        if ($f) { $WsId = $f.Ws.workspace_id; $TargetRoot = $f.Root } else { $WsId = $Workspace }
    }
}
if ($Query) {
    $q = $Query.ToLower()
    if ($WantKind -eq 'auto') {
        if ($q -match '\b(claude|claude code)\b') { $WantKind = 'claude' }
        elseif ($q -match '\b(agy|antigravity|gemini)\b') { $WantKind = 'agy' }
        elseif ($q -match '\bcodex\b') { $WantKind = 'codex' }
    }
    if ($q -match '(khong clear|kh.ng clear|no clear|keep context|giu ngu canh|gi. ng. c.nh)') { $NoClearEffective = $true }
    if (-not $WsId) {
        if ($q -match '(ben canh|b.n c.nh|sibling|panel kia|pane kia|tab nay|tab n.y)') { $WsId = $SelfWs; $TargetRoot = Get-ProjectRoot $SelfCwd }
        else { $f = Find-WorkspaceByText $Query; if ($f) { $WsId = $f.Ws.workspace_id; $TargetRoot = $f.Root } }
    }
    if (-not $Body) { $Body = ($Query -replace '^/?herdr\s*', '').Trim() }
}
if (-not $WsId) { $WsId = $SelfWs }
if (-not $TargetRoot) { $TargetRoot = Get-WorkspaceHomeRoot $WsId }
if ($AnyProject) { $TargetRoot = '' }
# A pane given with -PaneId is only a preference unless the caller needs that very pane.
$PinPane = [bool]$PaneId -and ($NoClearEffective -or $StrictPane)
$LastKey = $SelfPane + '|' + $(if ($TargetRoot) { $TargetRoot } else { $WsId })
if ([string]::IsNullOrWhiteSpace($Body)) { Fail 'Empty prompt: pass -Prompt, -PromptFile or -Query.' 1 }

# ---------------------------------------------------------------- target selection
$Excluded = @()

# No conversation yet: Claude Code keeps its default title until the first prompt; agy reports no
# agent_session until the first prompt (its title is always cmd.exe).
function Test-FreshSession($a) {
    if ($a.agent -eq 'claude') { return ([string]$a.terminal_title_stripped -eq 'Claude Code') }
    if ($a.agent -eq 'agy') {
        if (-not $a.agent_session) { return $true }
        $screen = Invoke-HerdrRaw @('agent', 'read', $a.pane_id, '--source', 'visible')
        return ($screen -match '(?i)context\s*[:=]?\s*0(?:\.0)?\s*%')
    }
    if ($a.agent -eq 'codex') {
        $screen = Invoke-HerdrRaw @('agent', 'read', $a.pane_id, '--source', 'recent-unwrapped', '--lines', '120')
        # Both a new session and /new show the welcome banner with no submitted turns.
        return ($screen -match 'OpenAI Codex') -and
            ($screen -match '(?m)^\s*' + [char]0x203a + ' Ask Codex to do anything\s*$') -and
            ([regex]::Matches($screen, '(?m)^\s*' + [char]0x203a + ' ').Count -eq 1)
    }
    return $false
}

# Higher = better. Panes that are idle and not in somebody else's conversation come first.
function Get-Rank($a, $state) {
    $score = 0
    if ($PaneId -and $a.pane_id -eq $PaneId) { $score += 500 }
    if ($WantKind -ne 'auto' -and $a.agent -eq $WantKind) { $score += 100 }
    $lt = $state.last_target.PSObject.Properties[$LastKey]
    if ($lt -and $lt.Value -eq $a.pane_id) { $score += 50 }
    # another sender talked to this pane recently: it is that sender's conversation (follow-ups land there)
    $last = Get-PaneToken $a 'xw_last'
    if ($last -and $last -ne $SelfPane) { $score -= 40 }
    if (Test-FreshSession $a) { $score += 30 }
    # 'done' = finished a run the user has not looked at yet; 'idle' = seen
    if ($a.agent_status -eq 'idle') { $score += 20 }
    if ($PreferKind -ne 'none' -and $a.agent -eq $PreferKind) { $score += 20 }
    if ($a.focused) { $score -= 30 }
    if ($a.agent -eq 'agy' -and (Test-AgyQuotaExhausted $state)) { $score -= 60 }
    if ($a.agent_session) { $score += 5 }
    return $score
}

# herdr status can flicker to idle while the agent is still running tools: confirm with two samples
# 2s apart, both idle/done and with no "busy" UI in the last lines. Costs ~2s per send.
function Confirm-Idle([string]$pane) {
    for ($i = 0; $i -lt 2; $i++) {
        $a = Get-AgentByPane $pane
        if (-not $a -or ($a.agent_status -notin 'idle', 'done')) { return $false }
        $tail = @(((Read-Pane $pane 40) -split "\r?\n") | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 8)
        if (($tail -join "`n") -match $BusyRegex) { return $false }
        if ($i -eq 0) { Start-Sleep -Milliseconds 2000 }
    }
    return $true
}

function Resolve-Target {
    $end = (Get-Date).AddSeconds($WaitBusySec)
    $announced = $false
    $kindWarned = $false
    while ($true) {
        $state = Get-State
        $cands = @(Get-Agents | Where-Object { $_.workspace_id -eq $WsId -and $_.pane_id -ne $SelfPane -and ($Excluded -notcontains $_.pane_id) })
        if ($TargetRoot) {
            $other = @($cands | Where-Object { -not (Test-SameProject $_) })
            if ($other.Count -gt 0) {
                $cands = @($cands | Where-Object { Test-SameProject $_ })
                if (-not $script:OtherAnnounced) {
                    Say ("Skipping panes of another project/worktree: " + (($other | ForEach-Object { "$($_.pane_id) ($($_.cwd))" }) -join ', ') + " (-AnyProject to allow).") 'DarkGray'
                    $script:OtherAnnounced = $true
                }
            }
        }
        if ($PinPane) { $cands = @($cands | Where-Object { $_.pane_id -eq $PaneId }) }
        if ($WantKind -ne 'auto') {
            $k = @($cands | Where-Object { $_.agent -eq $WantKind })
            if ($k.Count -gt 0) { $cands = $k }
            elseif ($cands.Count -gt 0 -and -not $kindWarned) { Say "No '$WantKind' agent in $WsId; using the agents that are actually running there." 'Yellow'; $kindWarned = $true }
        }
        if ($cands.Count -eq 0) {
            $where = if ($TargetRoot) { "project '$TargetRoot' in workspace '$WsId'" } else { "workspace '$WsId'" }
            return @{ Error = 'no_agent'; Message = "No agent found for $where (excluding own pane)." }
        }
        $avail = @($cands | Where-Object { $_.agent_status -in 'idle', 'done' -and -not (Test-LeasedByOther $_) })
        if ($avail.Count -gt 0) {
            # A fresh request should use an empty conversation before considering affinity,
            # an optional pane preference, or the preferred agent kind. Explicit follow-ups
            # and strict targets have already been restricted to their requested pane.
            $fresh = @($avail | Where-Object { Test-FreshSession $_ })
            if (-not $PinPane -and -not $NoClearEffective -and $fresh.Count -gt 0) {
                $avail = $fresh
            }
            $ranked = @($avail | Sort-Object -Property @{ Expression = { Get-Rank $_ $state }; Descending = $true }, pane_id)
            if ($DryRun) { return @{ Agent = $ranked[0]; State = $state; Ranked = $ranked } }
            $lostClaim = $false
            foreach ($c in $ranked) {
                if (-not (Confirm-Idle $c.pane_id)) { continue }
                if (Request-Claim $c) { return @{ Agent = $c; State = $state } }
                $lostClaim = $true
            }
            # status said idle but the pane looks busy (false idle), or another run claimed it first
            if ((Get-Date) -gt $end) { return @{ Error = 'busy_timeout'; Message = "Candidate panes never became free within $WaitBusySec s." } }
            if (-not $announced) {
                if ($lostClaim) { Say 'Another sender claimed the idle pane(s) first (xw_lease); waiting...' 'Yellow' }
                else { Say 'Candidate reports idle but still looks busy (spinner/esc to cancel); waiting...' 'Yellow' }
                $announced = $true
            }
            Start-Sleep -Seconds 3
            continue
        }
        $busy = @($cands | Where-Object { $_.agent_status -eq 'working' -or (Test-LeasedByOther $_) })
        if ($busy.Count -eq 0) {
            $desc = ($cands | ForEach-Object { "$($_.pane_id)=$($_.agent):$($_.agent_status)" }) -join ', '
            return @{ Error = 'blocked'; Message = "No available pane (all blocked/unknown): $desc. Ask the user; do not force." }
        }
        if ($DryRun) { return @{ Error = 'busy'; Message = 'All candidate panes are working right now (dry run does not wait).' } }
        if ((Get-Date) -gt $end) { return @{ Error = 'busy_timeout'; Message = "Candidate panes stayed busy for $WaitBusySec s." } }
        if (-not $announced) {
            Say ("All candidates are working (" + (($busy | ForEach-Object { $_.pane_id }) -join ', ') + "); waiting for an idle one (max $WaitBusySec s)...") 'Yellow'
            $announced = $true
        }
        Start-Sleep -Seconds 5
    }
}

# ---------------------------------------------------------------- send + collect
function New-Request([string]$id) {
    $tplPath = Join-Path $ScriptDir 'request-template.txt'
    if (Test-Path $tplPath) { $tpl = (Get-Content $tplPath -Raw -Encoding UTF8).Trim() }
    else { $tpl = '[xw#{ID} from {FROM} | {PROJECT} | {KIND}] {BODY}' + "`n`n" + '(Reply in this pane: first line exactly `[REPLY ' + $ARROW + ' {FROM} #{ID}]`, last line exactly `[END]`.)' }
    return $tpl.Replace('{ID}', $id).Replace('{FROM}', $SelfPane).Replace('{PROJECT}', $SelfProject).Replace('{KIND}', $SelfKind).Replace('{BODY}', $Body)
}

# Is our pasted request still sitting unsubmitted in the input box? Claude Code collapses a long or
# multi-line paste into "[Pasted text #N +M lines]", hiding the xw#<id>, so accept that placeholder too,
# but only in the last lines (the input box), not in the scrollback above it.
function Test-OwnPasteInInput([string]$visible, [string]$id) {
    if ($visible -match ('xw#' + $id)) { return $true }
    $bottom = (@($visible -split "\r?\n" | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 8)) -join "`n"
    return ($bottom -match '\[Pasted text #\d+')
}

function Send-And-Collect($agent) {
    $pane = $agent.pane_id
    $id = -join ((1..4) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) })
    $marker = "[REPLY $ARROW $SelfPane #$id]"
    $msg = New-Request $id
    $requestPath = $null
    if ($agent.agent -eq 'codex') {
        # Herdr's Windows terminal paste can lose the prefix and line breaks in Codex.
        $requestPath = Join-Path $StateDir ("request-" + [guid]::NewGuid().ToString('N') + ".txt")
        [IO.Directory]::CreateDirectory($StateDir) | Out-Null
        [IO.File]::WriteAllText($requestPath, $msg, [Text.UTF8Encoding]::new($false))
        $displayPath = $requestPath.Replace('\', '/')
        $msg = "Herdr peer request. Read the UTF-8 file at $displayPath and reply here using its markers."
    }
    try { return Submit-And-Collect $pane $id $marker $msg $requestPath }
    finally { if ($requestPath) { Remove-Item -LiteralPath $requestPath -ErrorAction SilentlyContinue } }
}

function Submit-And-Collect($pane, $id, $marker, $msg, $requestPath) {
    if ($requestPath) {
        # Codex can still be redrawing after /new. Submit only after the complete
        # one-line instruction has appeared in the active composer.
        Invoke-HerdrRaw @('pane', 'send-text', $pane, (ConvertTo-NativeArg $msg)) | Out-Null
        $ready = $false
        for ($tick = 0; $tick -lt 10; $tick++) {
            Start-Sleep -Milliseconds 400
            $visible = Invoke-HerdrRaw @('agent', 'read', $pane, '--source', 'visible')
            $composer = [regex]::Split($visible, '(?m)^\s*' + [char]0x203a + ' ')[-1]
            $ready = ($composer -ne $visible) -and (($composer -replace '\s', '').StartsWith(
                ($msg -replace '\s', '')))
            if ($ready) { break }
        }
        if (-not $ready) { Fail "Codex in $pane did not display the complete request path; inspect its input." 1 }
        $resp = Invoke-HerdrRaw @('agent', 'send-keys', $pane, 'enter')
    } else {
        $resp = Invoke-HerdrRaw @('agent', 'prompt', $pane, (ConvertTo-NativeArg $msg), '--wait', '--until', 'idle', '--timeout', '20000')
    }
    if ($resp -match 'agent_prompt_stalled') {
        # pasted but maybe not submitted: only press enter if OUR text is visibly sitting in the input
        $vis = Invoke-HerdrRaw @('agent', 'read', $pane, '--source', 'visible', '--lines', '40')
        if (Test-OwnPasteInInput $vis $id) {
            Say 'Prompt pasted but not submitted; sending enter once.' 'Yellow'
            Invoke-HerdrRaw @('agent', 'send-keys', $pane, 'enter') | Out-Null
        }
    } elseif ($resp -match '"error"' -and $resp -notmatch '"code":"timeout"') {
        return @{ Status = 'error'; Id = $id; Marker = $marker; Body = ''; Text = $resp }
    }

    $start = Get-Date
    $deadline = $start.AddSeconds($TimeoutSec)
    $stable = 0
    $prevText = $null
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 3
        $a = Get-AgentByPane $pane
        if (-not $a) { return @{ Status = 'error'; Id = $id; Marker = $marker; Body = ''; Text = "Agent in $pane disappeared." } }
        if ($a.agent_status -eq 'working') { $stable = 0; continue }
        $text = Read-Pane $pane 400
        $r = Find-Reply $text $marker
        # herdr status alone is NOT trustworthy (agy reports idle for 12s+ while running tools).
        # Done = status idle/done AND pane text unchanged since last tick AND no "busy" UI in the last lines.
        # (compare without the last 3 lines so a ticking footer/statusline cannot block completion forever)
        $ls = @($text -split "\r?\n")
        $core = if ($ls.Count -gt 3) { ($ls[0..($ls.Count - 4)]) -join "`n" } else { $text }
        $unchanged = ($null -ne $prevText) -and ($core -eq $prevText)
        $prevText = $core
        $tailLines = @(($text -split "\r?\n") | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 8)
        $busyUi = (($tailLines -join "`n") -match $BusyRegex)
        if (($a.agent_status -in 'idle', 'done') -and $unchanged -and -not $busyUi) { $stable++ } else { $stable = 0 }
        if ($r.Found -and $stable -ge 2) { return @{ Status = 'ok'; Id = $id; Marker = $marker; Body = $r.Body; Ended = $r.Ended; Text = $text } }
        if ($a.agent_status -eq 'blocked' -and -not $r.Found) { return @{ Status = 'blocked'; Id = $id; Marker = $marker; Body = ''; Text = $text } }
        if (-not $r.Found -and $stable -ge 4 -and ((Get-Date) - $start).TotalSeconds -gt 15) {
            $tail = (($text -split "\r?\n") | Select-Object -Last 15) -join "`n"
            if ($tail -match $QuotaRegex) { return @{ Status = 'quota'; Id = $id; Marker = $marker; Body = ''; Text = $text } }
            return @{ Status = 'unmarked'; Id = $id; Marker = $marker; Body = (Trim-Chrome (($text -split "\r?\n" | Select-Object -Last 60) -join "`n")); Text = $text }
        }
    }
    $text = Read-Pane $pane 400
    return @{ Status = 'timeout'; Id = $id; Marker = $marker; Body = (Trim-Chrome (($text -split "\r?\n" | Select-Object -Last 60) -join "`n")); Text = $text }
}

function Prepare-Target($agent, $state) {
    $pane = $agent.pane_id
    $key = Get-ContactKey $agent
    $needClear = $false
    if ($ForceClear) { $needClear = $true }
    elseif (-not $NoClearEffective) {
        $p = $state.touched.PSObject.Properties[$key]
        $last = Get-PaneToken $agent 'xw_last'
        if (-not $p) { $needClear = $true }
        # another sender talked to the pane after us: its context is theirs now, not our conversation
        elseif ($last -and $last -ne $SelfPane) { $needClear = $true }
        else {
            try { if (([DateTime]::UtcNow - (ConvertTo-UtcDate $p.Value)).TotalMinutes -gt $SessionIdleMinutes) { $needClear = $true } } catch { $needClear = $true }
        }
    }
    if ($needClear) {
        $reset = if ($agent.agent -eq 'codex') { '/new' } else { '/clear' }
        Say "Fresh context: sending $reset to $pane ($($agent.agent))..." 'Cyan'
        $resetResult = Invoke-HerdrRaw @('agent', 'prompt', $pane, $reset)
        if ($resetResult -match '"error"') { Fail "Cannot start a fresh context in $pane ($resetResult)." 1 }
        Start-Sleep -Milliseconds 1800
        if ($agent.agent -eq 'codex') {
            $screen = Invoke-HerdrRaw @('agent', 'read', $pane, '--source', 'visible')
            if ($screen -match 'Where should the new conversation run' -and
                $screen -match ('(?m)^\s*' + [char]0x203a + ' 1\. Use current Git worktree')) {
                Invoke-HerdrRaw @('agent', 'send-keys', $pane, 'enter') | Out-Null
                Start-Sleep -Milliseconds 1800
            }
        }
        if (-not (Wait-Available $pane 20)) { Fail "$pane did not return to idle after $reset." 1 }
    }
    if (-not $NoSanitize) {
        # ctrl+u only, and only because the pane is confirmed idle/done. Never esc.
        Invoke-HerdrRaw @('agent', 'send-keys', $pane, 'ctrl+u') | Out-Null
        Start-Sleep -Milliseconds 250
    }
    return $needClear
}

# ---------------------------------------------------------------- model/effort for claude & agy targets
# `/model X` and `/effort X` in Claude Code also SAVE X as the default for new sessions
# (~/.claude/settings.json: "model" and modelSettings.<id>.effortLevel). In agy they also save
# "model" in ~/.gemini/antigravity-cli/settings.json. Running sessions keep the switched model
# when the file is restored, so: snapshot settings.json, switch, restore.
# agy model ids are "<family>-<effort>" and not every family has every effort (carbon has no xhigh).
# Check the candidate against `agy models` (the live list) instead of trusting a hardcoded table:
# missing effort -> nearest available effort of the same family; missing family (lineup changed) ->
# do not guess, keep the current model and warn. If the list cannot be fetched, try the id as-is
# (agy answers "Invalid model" and the switch is reported as not confirmed).
$script:AgyModelIds = $null
function Get-AgyModelIds {
    if ($null -eq $script:AgyModelIds) {
        $ids = @()
        try {
            $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
            $ids = @(& agy models 2>$null | ForEach-Object { $_.ToString() } | Where-Object { $_ -match '^\S+\t' } | ForEach-Object { ($_ -split "`t")[0] })
        } catch { $ids = @() } finally { $ErrorActionPreference = $prev }
        $script:AgyModelIds = $ids
    }
    return $script:AgyModelIds
}

function Resolve-AgyModelId([string]$family, [string]$effort) {
    $want = "$family-$effort"
    $ids = Get-AgyModelIds
    if ($ids.Count -eq 0) { return @{ Model = $want; Effort = $effort } }
    if ($ids -contains $want) { return @{ Model = $want; Effort = $effort } }
    $order = @('low', 'medium', 'high', 'xhigh')
    $have = @($order | Where-Object { $ids -contains "$family-$_" })
    if ($have.Count -eq 0) {
        Say "WARNING: agy has no '$family-*' model any more (see 'agy models'); keeping the peer's current model. Update the tier table in Resolve-ModelPlan." 'Yellow'
        return @{ Model = 'keep'; Effort = 'keep' }
    }
    $wi = [Array]::IndexOf($order, $effort)
    # nearest effort; on a tie take the lower (cheaper) one
    $best = $have | Sort-Object { [Math]::Abs([Array]::IndexOf($order, $_) - $wi) }, { [Array]::IndexOf($order, $_) } | Select-Object -First 1
    Say "agy has no $want; using $family-$best." 'Yellow'
    return @{ Model = "$family-$best"; Effort = $best }
}

function Resolve-ModelPlan([bool]$cleared, [string]$kind) {
    $m = $Model
    if ($kind -eq 'agy') {
        if ($m -eq 'auto') { $m = if ($cleared) { 'flash' } else { 'keep' } }
        $family = switch ($m) {
            'keep'       { 'keep' }
            'flash_lite' { 'gemini-4-neon' }
            'haiku'      { 'gemini-4-neon' }
            'neon'       { 'gemini-4-neon' }
            'flash'      { 'gemini-4-carbon' }
            'sonnet'     { 'gemini-4-carbon' }
            'carbon'     { 'gemini-4-carbon' }
            'pro'        { 'gemini-4-hydrogen' }
            'opus'       { 'gemini-4-hydrogen' }
            'fable'      { 'gemini-4-hydrogen' }
            'hydrogen'   { 'gemini-4-hydrogen' }
            default      { 'gemini-4-carbon' }
        }
        $e = $Effort
        if ($e -eq 'auto') {
            $e = if ($family -eq 'keep') { 'keep' } elseif ($family -eq 'gemini-4-neon') { 'low' } else { 'medium' }
        }
        if ($e -eq 'max') { $e = 'xhigh' }
        if ($family -eq 'keep') { return @{ Model = 'keep'; Effort = $e } }
        return (Resolve-AgyModelId $family $e)
    }
    if ($m -eq 'auto') { $m = if ($cleared) { 'sonnet' } else { 'keep' } }
    $m = switch ($m) {
        'flash_lite' { 'haiku' }
        'neon'       { 'haiku' }
        'flash'      { 'sonnet' }
        'carbon'     { 'sonnet' }
        'pro'        { 'opus' }
        'hydrogen'   { 'opus' }
        default      { $m }
    }
    $e = $Effort
    if ($e -eq 'auto') {
        $e = switch ($m) { 'keep' { 'keep' } 'haiku' { 'low' } default { 'medium' } }
    }
    return @{ Model = $m; Effort = $e }
}

# Confirmation of a slash command = its result line appears MORE often than before the command was sent.
# Matching text after the echoed command is not enough: the "Switch model?" dialog path has no echo, and
# an older echo of the same command with its result line would pass before the new one applied.
function Measure-Regex([string]$text, [string]$regex) { return ([regex]::Matches($text, $regex)).Count }
function Read-Recent([string]$pane) { return (Invoke-HerdrRaw @('agent', 'read', $pane, '--source', 'recent-unwrapped', '--lines', '300')) }

function Invoke-SlashConfirmed([string]$pane, [string]$cmd, [string]$okRegex) {
    $base = Measure-Regex (Read-Recent $pane) $okRegex
    Invoke-HerdrRaw @('agent', 'prompt', $pane, $cmd) | Out-Null
    $end = (Get-Date).AddSeconds(12)
    $pressed = $false
    while ((Get-Date) -lt $end) {
        Start-Sleep -Milliseconds 700
        $v = Invoke-HerdrRaw @('agent', 'read', $pane, '--source', 'visible', '--lines', '40')
        # conversation has history -> Claude replaces the input with a "Switch model?" dialog (no echo of
        # the command) whose option 1 "Yes, switch to ..." is preselected
        $bottom = (@($v -split "\r?\n" | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 10)) -join "`n"
        if (-not $pressed -and $bottom -match 'Switch model\?' -and $bottom -match '(?m)^\s*\S?\s*1\. Yes, switch to') {
            Invoke-HerdrRaw @('agent', 'send-keys', $pane, 'enter') | Out-Null
            $pressed = $true
            continue
        }
        if ((Measure-Regex (Read-Recent $pane) $okRegex) -gt $base) { return $true }
    }
    return $false
}

function Invoke-AgySlash([string]$pane, [string]$cmd, [string]$okRegex) {
    $bad = '(?i)Invalid (model|effort)'
    $before = Read-Recent $pane
    $baseOk = Measure-Regex $before $okRegex
    $baseBad = Measure-Regex $before $bad
    Invoke-HerdrRaw @('agent', 'prompt', $pane, $cmd) | Out-Null
    $end = (Get-Date).AddSeconds(12)
    while ((Get-Date) -lt $end) {
        Start-Sleep -Milliseconds 500
        $v = Read-Recent $pane
        if ((Measure-Regex $v $bad) -gt $baseBad) { return $false }
        if ((Measure-Regex $v $okRegex) -gt $baseOk) { return $true }
    }
    return $false
}

function Set-AgentModelWithRestore([string]$pane, [string]$settings, [string]$mutexName, [string[]]$ignoreKeys, [scriptblock]$Apply, $plan) {
    $result = @{ Model = $plan.Model; Effort = $plan.Effort; Ok = $true; Note = '' }
    if ($plan.Model -eq 'keep' -and $plan.Effort -eq 'keep') { return $result }
    $mtx = New-Object System.Threading.Mutex($false, $mutexName)
    $held = $false
    try {
        try { $held = $mtx.WaitOne(30000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) {
            # Another run is switching a peer right now: its snapshot/restore of settings.json would race
            # with ours and could leave the switched model as the global default. Do not switch.
            $result.Ok = $false; $result.Model = 'keep'; $result.Effort = 'keep'
            $result.Note += "settings lock busy for 30 s, model/effort NOT switched; "
            Say "WARNING: $($result.Note)" 'Yellow'
            return $result
        }
        $before = if (Test-Path $settings) { [IO.File]::ReadAllBytes($settings) } else { $null }
        try {
            & $Apply $result
        } finally {
            Restore-SettingsFile $settings $before $ignoreKeys $result
        }
    } finally {
        if ($held) { $mtx.ReleaseMutex() }
        $mtx.Dispose()
    }
    if (-not $result.Ok) { Say "WARNING: $($result.Note)check the pane footer for the active model." 'Yellow' }
    return $result
}

function Set-ClaudeModel([string]$pane, $plan) {
    $cfgDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.claude' }
    $settings = Join-Path $cfgDir 'settings.json'
    return Set-AgentModelWithRestore $pane $settings 'herdr-claude-settings' @('model', 'modelSettings') {
        param($result)
        if ($plan.Model -ne 'keep') {
            Say "Setting model of $pane to $($plan.Model)..." 'Cyan'
            if (-not (Invoke-SlashConfirmed $pane "/model $($plan.Model)" ('(?i)Set model to ' + $plan.Model))) {
                $result.Ok = $false; $result.Note += "model not confirmed; "
            }
        }
        if ($plan.Effort -ne 'keep') {
            if (-not (Invoke-SlashConfirmed $pane "/effort $($plan.Effort)" ('(?i)Set effort level to ' + $plan.Effort))) {
                $result.Ok = $false; $result.Note += "effort not confirmed; "
            }
        }
    } $plan
}

function Set-AgyModel([string]$pane, $plan) {
    $settings = Join-Path $env:USERPROFILE '.gemini\antigravity-cli\settings.json'
    return Set-AgentModelWithRestore $pane $settings 'herdr-agy-settings' @('model') {
        param($result)
        if ($plan.Model -ne 'keep') {
            Say "Setting model of $pane to $($plan.Model)..." 'Cyan'
            if (-not (Invoke-AgySlash $pane "/model $($plan.Model)" '(?i)Model (already )?set to')) {
                $result.Ok = $false; $result.Note += "model not confirmed; "
            }
        } elseif ($plan.Effort -ne 'keep') {
            Say "Setting effort of $pane to $($plan.Effort)..." 'Cyan'
            if (-not (Invoke-AgySlash $pane "/effort $($plan.Effort)" '(?i)Effort (already )?set to')) {
                $result.Ok = $false; $result.Note += "effort not confirmed; "
            }
        }
    } $plan
}

function Remove-JsonKeys($o, [string[]]$keys) {
    if ($o) { foreach ($k in $keys) { if ($o.PSObject.Properties[$k]) { $o.PSObject.Properties.Remove($k) } } }
    return $o
}

function Restore-SettingsFile([string]$settings, $before, [string[]]$ignoreKeys, $result) {
    Start-Sleep -Milliseconds 400
    $now = if (Test-Path $settings) { [IO.File]::ReadAllBytes($settings) } else { $null }
    if ($null -eq $before) {
        if ($null -ne $now) { $result.Note += "settings.json was created by /model (left in place); " }
        return
    }
    if ($null -ne $now -and [Convert]::ToBase64String($now) -eq [Convert]::ToBase64String($before)) { return }
    # restore bytes only if nothing besides model keys changed meanwhile
    $same = $false
    try {
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        $a = Remove-JsonKeys ($utf8.GetString($before) | ConvertFrom-Json) $ignoreKeys
        $b = Remove-JsonKeys ($utf8.GetString($now) | ConvertFrom-Json) $ignoreKeys
        $same = (($a | ConvertTo-Json -Depth 30 -Compress) -eq ($b | ConvertTo-Json -Depth 30 -Compress))
    } catch {}
    if ($same) { [IO.File]::WriteAllBytes($settings, $before) }
    else {
        $result.Note += "settings.json changed elsewhere during the switch, NOT restored: check 'model' in $settings; "
        Say "WARNING: $settings changed by someone else during /model; default model may now be $($result.Model). Check it." 'Yellow'
    }
}

# ---------------------------------------------------------------- main
$final = $null
$target = $null
$cleared = $false
for ($attempt = 1; $attempt -le 4; $attempt++) {
    $rt = Resolve-Target
    if ($rt.Error -and $final -and $final.Status -eq 'quota') {
        # every other pane is gone/busy/blocked: report the quota result itself, not "no agent"
        Say "No other pane to try after the quota hit ($($rt.Message))." 'Yellow'
        break
    }
    if ($rt.Error) {
        $code = switch ($rt.Error) { 'no_agent' { 2 } 'blocked' { 3 } default { 4 } }
        Fail $rt.Message $code
    }
    $target = $rt.Agent
    if ($DryRun -and $JsonOutput) {
        $dp = if ($target.agent -in 'claude', 'agy') { Resolve-ModelPlan (-not $NoClearEffective) $target.agent } else { $null }
        [pscustomobject]@{
            status = 'dry_run'; code = 0; workspace = $WsId; pane = $target.pane_id; agent = $target.agent
            agent_status = $target.agent_status; cwd = $target.cwd; self = $SelfPane; project = $TargetRoot
            ranked = @($rt.Ranked | ForEach-Object { [pscustomobject]@{ pane = $_.pane_id; agent = $_.agent; status = $_.agent_status; score = (Get-Rank $_ $rt.State); cwd = $_.cwd } })
            model = $(if ($dp) { $dp.Model } else { $null }); effort = $(if ($dp) { $dp.Effort } else { $null })
            request = (New-Request 'dry0')
        } | ConvertTo-Json -Depth 4
        exit 0
    }
    if ($DryRun) {
        Say "[DRY RUN] would send to $($target.pane_id) kind=$($target.agent) status=$($target.agent_status) cwd=$($target.cwd)" 'Green'
        Say "[DRY RUN] self=$SelfPane ($SelfKind, $SelfProject) workspace=$WsId project=$TargetRoot wantKind=$WantKind preferKind=$PreferKind pin=$PinPane" 'Green'
        foreach ($c in @($rt.Ranked)) { Say ("[DRY RUN]   {0,-8} {1,-6} {2,-5} score={3,4}  {4}" -f $c.pane_id, $c.agent, $c.agent_status, (Get-Rank $c $rt.State), $c.cwd) 'DarkGray' }
        if ($target.agent -in 'claude', 'agy') {
            $dp = Resolve-ModelPlan (-not $NoClearEffective) $target.agent
            Say "[DRY RUN] $($target.agent) model=$($dp.Model) effort=$($dp.Effort) (if the pane gets /clear; follow-up without clear keeps the current model unless -Model is given)" 'Green'
        }
        Write-Output (New-Request 'dry0')
        exit 0
    }
    $cleared = Prepare-Target $target $rt.State
    $modelInfo = $null
    if ($target.agent -in 'claude', 'agy') {
        $plan = Resolve-ModelPlan $cleared $target.agent
        $modelInfo = if ($target.agent -eq 'claude') { Set-ClaudeModel $target.pane_id $plan } else { Set-AgyModel $target.pane_id $plan }
        if (-not (Wait-Available $target.pane_id 10)) {
            Fail "$($target.pane_id) is not idle after /model (dialog left open?). Read the pane; do not send esc without the user's OK." 3
        }
        if (-not $NoSanitize) { Invoke-HerdrRaw @('agent', 'send-keys', $target.pane_id, 'ctrl+u') | Out-Null; Start-Sleep -Milliseconds 250 }
    }
    $contactKey = Get-ContactKey $target
    $tgtPane = [string]$target.pane_id
    Update-State {
        param($s)
        $now = [DateTime]::UtcNow.ToString('o')
        Set-Key $s.touched $contactKey $now
        Set-Key $s.last_target $LastKey $tgtPane
    }
    Set-PaneToken $tgtPane 'xw_last' $SelfPane ([Math]::Min(86400000, $SessionIdleMinutes * 60000)) | Out-Null

    Say "Sending to $($target.pane_id) ($($target.agent)) ..." 'Green'
    $final = Send-And-Collect $target

    if ($final.Status -eq 'quota') {
        # No in-band model switching (unverified for agy). Mark, exclude this pane, pick another one.
        Say "$($target.pane_id) is out of quota; marking and trying another pane..." 'Red'
        if ($target.agent -eq 'agy') {
            Update-State { param($s) Set-Key $s.quota 'agy_exhausted_at' ([DateTime]::UtcNow.ToString('o')) }
        }
        $Excluded += $target.pane_id
        Release-Claim
        continue
    }
    break
}

Release-Claim
if (-not $final) { Fail 'No reply collected.' 1 }

if ($final.Status -eq 'ok' -and $target.agent -eq 'agy') {
    Update-State { param($s) if ($s.quota.PSObject.Properties['agy_exhausted_at']) { $s.quota.PSObject.Properties.Remove('agy_exhausted_at') } }
}

$code = switch ($final.Status) { 'ok' { 0 } 'error' { 1 } 'blocked' { 3 } 'timeout' { 4 } 'unmarked' { 5 } 'quota' { 6 } default { 1 } }
if ($final.Status -eq 'quota') { $final.Body = (($final.Text -split "\r?\n") | Select-Object -Last 15) -join "`n" }
if ($JsonOutput) {
    [pscustomobject]@{
        status = $final.Status; code = $code; workspace = $WsId; pane = $target.pane_id; agent = $target.agent
        id = $final.Id; cleared = $cleared
        model = $(if ($modelInfo) { $modelInfo.Model } else { $null })
        effort = $(if ($modelInfo) { $modelInfo.Effort } else { $null })
        model_note = $(if ($modelInfo) { $modelInfo.Note } else { $null })
        reply = $final.Body
    } | ConvertTo-Json -Depth 4
} else {
    $mtxt = if ($modelInfo) { " model=$($modelInfo.Model) effort=$($modelInfo.Effort)" } else { '' }
    Write-Host ("[herdr-comm] status={0} target={1} kind={2} id={3} cleared={4}{5}" -f $final.Status, $target.pane_id, $target.agent, $final.Id, $cleared, $mtxt) -ForegroundColor Cyan
    switch ($final.Status) {
        'ok' { Write-Output $final.Body }
        'unmarked' { Write-Host 'WARNING: peer did not use the [REPLY] marker. Raw tail of the pane follows; verify before trusting.' -ForegroundColor Yellow; Write-Output $final.Body }
        'timeout' { Write-Host "WARNING: no complete reply within $TimeoutSec s. Raw tail follows (peer may still be working)." -ForegroundColor Yellow; Write-Output $final.Body }
        'quota' { Write-Host "Every pane tried is OUT OF QUOTA (last: $($target.pane_id)). Raw tail follows; see the skill's quota row." -ForegroundColor Yellow; Write-Output $final.Body }
        'blocked' { Write-Host 'Peer is BLOCKED waiting for a human answer. Read the pane and tell the user; do not answer for them.' -ForegroundColor Yellow }
        default { Write-Output $final.Text }
    }
}
exit $code
