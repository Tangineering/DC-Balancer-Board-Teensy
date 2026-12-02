# laptop_setup.ps1 -- one-time setup of the bench laptop for the Pi emulator (WQ-076).
#
# Run ONCE, as administrator, from the PiEmulator folder:
#   Right-click PowerShell > Run as administrator, then
#   powershell -ExecutionPolicy Bypass -File .\laptop_setup.ps1
#
# Steps (each prints PASS, WARN or FAIL):
#   1. administrator rights
#   2. the wired Ethernet adapter (or -AdapterName "<name>"); a dedicated USB
#      Ethernet dongle is recommended, because this adapter loses its normal
#      network settings while the bench address is set
#   3. static IPv4 192.168.1.100/24 on that adapter (the Pi's address, no
#      gateway).  The script prints the adapter's present settings, asks for
#      confirmation (-Yes skips the question), and saves them to
#      laptop_setup_previous_<adapter>.json, which -Revert restores
#   4. Windows Firewall: an inbound allow rule for UDP 5000, allow rules for
#      PiEmulator.exe and the laptop's Python (the fallback script), and the
#      removal of any inbound BLOCK rule for those programs (Windows makes one
#      when its network-access prompt is cancelled)
#   5. the laptop's Python version, if any (information only: the exe needs none)
#   6. PiEmulator.exe self-test (offline: 127.0.0.1 and a fake Teensy)
#   7. desktop shortcuts "Pi Emulator" -> "Start Pi Emulator.cmd" and
#      "Pi Emulator - Collect Logs" -> "Collect Logs.cmd"
#
# -DryRun prints what each step would change and changes nothing; it does
#   not run the executable either.
# -Revert restores the saved adapter settings (or DHCP when none were saved)
#   and removes the firewall rules this script added.
#
# Windows PowerShell 5.1 compatible.

param(
    [switch]$DryRun,
    [switch]$Revert,
    [switch]$Yes,
    [string]$AdapterName = "",
    [switch]$NoShortcut
)

$ErrorActionPreference = "Stop"
$Ip = "192.168.1.100"
$Prefix = 24
$RulePrefix = "Pi Emulator"
$PortRule = "Pi Emulator UDP 5000 (WQ-076)"
$Here = $PSScriptRoot
if (-not $Here) { $Here = Split-Path -Parent $MyInvocation.MyCommand.Path }
$script:Results = @()

function Report([string]$Step, [string]$Status, [string]$Detail) {
    $script:Results += ,@($Step, $Status)
    Write-Host ("{0,-22} {1,-5} {2}" -f $Step, $Status, $Detail)
}

function Would([string]$Text) {
    Write-Host ("    DRY RUN - would: " + $Text)
}

function Finish() {
    Write-Host ""
    $fails = @($script:Results | Where-Object { $_[1] -eq "FAIL" })
    if ($fails.Count -eq 0) { Write-Host "SETUP PASS"; exit 0 }
    Write-Host ("SETUP FAIL (" + $fails.Count + " step(s))")
    exit 1
}

function Get-AdapterConfig($idx) {
    $ipif = Get-NetIPInterface -InterfaceIndex $idx -AddressFamily IPv4
    $addrs = @(Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction SilentlyContinue |
               Where-Object { $_.PrefixOrigin -ne "WellKnown" } |
               ForEach-Object { @{ ip = $_.IPAddress; prefix = $_.PrefixLength } })
    $gw = @(Get-NetRoute -InterfaceIndex $idx -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
            ForEach-Object { $_.NextHop })
    $dns = @((Get-DnsClientServerAddress -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses)
    return @{ dhcp = ($ipif.Dhcp -eq "Enabled"); addresses = $addrs; gateways = $gw; dns = $dns }
}

function Format-Config($c) {
    $a = ($c.addresses | ForEach-Object { $_.ip + "/" + $_.prefix }) -join ", "
    return ("DHCP " + $(if ($c.dhcp) { "on" } else { "off" }) + "; addresses " + $(if ($a) { $a } else { "none" }) +
            "; gateway " + $(if ($c.gateways) { $c.gateways -join ", " } else { "none" }) +
            "; DNS " + $(if ($c.dns) { $c.dns -join ", " } else { "none" }))
}

$mode = ""
if ($DryRun) { $mode = " - DRY RUN, nothing is changed" }
if ($Revert) { $mode = " - REVERT" + $mode }
Write-Host ("Pi emulator laptop setup (WQ-076)" + $mode)
Write-Host ""

# 1. Administrator ---------------------------------------------------------------
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { Report "1 administrator" "PASS" "running elevated" }
elseif ($DryRun) { Report "1 administrator" "PASS" "not elevated (allowed in -DryRun; the real run needs 'Run as administrator')" }
else { Report "1 administrator" "FAIL" "right-click PowerShell > Run as administrator, then run this script again"; Finish }

# 2. Adapter ---------------------------------------------------------------------
$adapter = $null
try {
    if ($AdapterName) {
        $adapter = Get-NetAdapter -Name $AdapterName -ErrorAction Stop
    } else {
        $wired = @(Get-NetAdapter -Physical | Where-Object { $_.MediaType -eq "802.3" -and $_.Name -notmatch "Wi-?Fi|Wireless|Bluetooth" })
        if ($wired.Count -eq 1) { $adapter = $wired[0] }
        elseif ($wired.Count -eq 0) { Report "2 adapter" "FAIL" "no wired Ethernet adapter found (plug in the USB Ethernet dongle, or pass -AdapterName)" }
        else { Report "2 adapter" "FAIL" ("several wired adapters, choose one with -AdapterName: " + (($wired | ForEach-Object { '"' + $_.Name + '" (' + $_.InterfaceDescription + ')' }) -join ", ")) }
    }
} catch {
    Report "2 adapter" "FAIL" ("adapter '" + $AdapterName + "' not found: " + $_.Exception.Message)
}
if ($adapter) { Report "2 adapter" "PASS" ($adapter.Name + " (" + $adapter.InterfaceDescription + "), link " + $adapter.Status) }
elseif ($Revert) { Finish }     # review B4: -Revert without an adapter exits non-zero

$SaveFile = ""
if ($adapter) { $SaveFile = Join-Path $Here ("laptop_setup_previous_" + ($adapter.Name -replace '[^A-Za-z0-9_-]', '_') + ".json") }

# 3. Static address ---------------------------------------------------------------
if ($adapter) {
    $idx = $adapter.ifIndex
    $cur = Get-AdapterConfig $idx
    Write-Host ("    present settings of " + $adapter.Name + ": " + (Format-Config $cur))
    $ok = @($cur.addresses | Where-Object { $_.ip -eq $Ip -and $_.prefix -eq $Prefix })
    if ($Revert) {
        $prev = $null
        if (Test-Path $SaveFile) { $prev = Get-Content $SaveFile -Raw | ConvertFrom-Json }
        $what = "DHCP (no saved settings)"
        if ($prev) { $what = "the saved settings in " + $SaveFile }
        if ($DryRun) { Would ("restore " + $adapter.Name + " to " + $what); Report "3 static address" "PASS" "dry run" }
        else {
            try {
                Remove-NetIPAddress -InterfaceIndex $idx -IPAddress $Ip -Confirm:$false -ErrorAction SilentlyContinue
                if ((-not $prev) -or $prev.dhcp) {
                    Set-NetIPInterface -InterfaceIndex $idx -Dhcp Enabled
                    Set-DnsClientServerAddress -InterfaceIndex $idx -ResetServerAddresses
                } else {
                    foreach ($a in $prev.addresses) {
                        New-NetIPAddress -InterfaceIndex $idx -IPAddress $a.ip -PrefixLength $a.prefix -ErrorAction SilentlyContinue | Out-Null
                    }
                    foreach ($g in $prev.gateways) {
                        New-NetRoute -InterfaceIndex $idx -DestinationPrefix "0.0.0.0/0" -NextHop $g -ErrorAction SilentlyContinue | Out-Null
                    }
                    if ($prev.dns) { Set-DnsClientServerAddress -InterfaceIndex $idx -ServerAddresses $prev.dns }
                }
                Report "3 static address" "PASS" ($adapter.Name + " restored to " + $what)
            } catch {
                Report "3 static address" "FAIL" $_.Exception.Message
            }
        }
    } elseif ($ok.Count -ge 1) {
        Report "3 static address" "PASS" ($Ip + "/" + $Prefix + " already set on " + $adapter.Name)
    } elseif ($DryRun) {
        Would ("save the present settings to " + $SaveFile)
        Would ("disable DHCP on " + $adapter.Name + ", remove its other IPv4 addresses and set " + $Ip + "/" + $Prefix + " with no gateway")
        Report "3 static address" "PASS" "dry run"
    } else {
        $go = $Yes
        if (-not $go) {
            Write-Host ("    This removes the present IPv4 settings of '" + $adapter.Name + "' (saved for -Revert).")
            $ans = Read-Host "    Type YES to continue"
            $go = ($ans -eq "YES")
        }
        if (-not $go) {
            Report "3 static address" "FAIL" "not confirmed; nothing changed (use a dedicated USB Ethernet dongle, or -AdapterName)"
        } else {
            try {
                if (-not (Test-Path $SaveFile)) { $cur | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $SaveFile }
                Set-NetIPInterface -InterfaceIndex $idx -Dhcp Disabled
                $cur.addresses | Where-Object { $_.ip -ne $Ip } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $idx -IPAddress $_.ip -Confirm:$false -ErrorAction SilentlyContinue }
                Get-NetRoute -InterfaceIndex $idx -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
                New-NetIPAddress -InterfaceIndex $idx -IPAddress $Ip -PrefixLength $Prefix -ErrorAction Stop | Out-Null
                Report "3 static address" "PASS" ($Ip + "/" + $Prefix + " set on " + $adapter.Name + "; previous settings saved to " + $SaveFile)
            } catch {
                Report "3 static address" "FAIL" $_.Exception.Message
            }
        }
    }
    # Review A6: the bench subnet on a second interface takes the Teensy's traffic.
    $others = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -like "192.168.1.*" -and $_.InterfaceIndex -ne $idx })
    if ($others.Count -gt 0) {
        Report "3b subnet" "WARN" ("192.168.1.0/24 is also on " + (($others | ForEach-Object { $_.InterfaceAlias + " " + $_.IPAddress }) -join ", ") + ": disconnect that network during bench runs")
    }
} else {
    Report "3 static address" "FAIL" "no adapter (step 2)"
}

# 4. Firewall --------------------------------------------------------------------
$programs = @()
$exePath = Join-Path $Here "PiEmulator.exe"
if (Test-Path $exePath) { $programs += $exePath }
try {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $pyexe = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($pyexe -and (Test-Path $pyexe)) { $programs += $pyexe }
    }
} catch { }
if ($Revert) {
    $mine = @(Get-NetFirewallRule -DisplayName ($RulePrefix + "*") -ErrorAction SilentlyContinue)
    if ($DryRun) { Would ("remove " + $mine.Count + " firewall rule(s) named '" + $RulePrefix + "*'"); Report "4 firewall" "PASS" "dry run" }
    else { $mine | Remove-NetFirewallRule; Report "4 firewall" "PASS" ($mine.Count.ToString() + " rule(s) removed") }
    Finish
}
$fwNotes = @()
$fwFail = $false
$blocks = @()
foreach ($p in $programs) {
    $blocks += @(Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue | Get-NetFirewallRule -ErrorAction SilentlyContinue |
                 Where-Object { $_.Action -eq "Block" -and $_.Direction -eq "Inbound" })
}
if ($DryRun) {
    if (-not (Get-NetFirewallRule -DisplayName $PortRule -ErrorAction SilentlyContinue)) { Would ("add inbound rule '" + $PortRule + "': UDP local port 5000, allow, all profiles") }
    foreach ($p in $programs) { Would ("add inbound allow rule for program " + $p) }
    foreach ($b in $blocks) { Would ("remove inbound BLOCK rule '" + $b.DisplayName + "'") }
    Report "4 firewall" "PASS" "dry run"
} else {
    try {
        if (-not (Get-NetFirewallRule -DisplayName $PortRule -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName $PortRule -Direction Inbound -Protocol UDP -LocalPort 5000 -Action Allow -Profile Any | Out-Null
            $fwNotes += "UDP 5000 rule added"
        } else { $fwNotes += "UDP 5000 rule exists" }
        foreach ($p in $programs) {
            $name = $RulePrefix + " program " + (Split-Path -Leaf $p) + " (WQ-076)"
            if (-not (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)) {
                New-NetFirewallRule -DisplayName $name -Direction Inbound -Program $p -Protocol UDP -Action Allow -Profile Any | Out-Null
            }
            $fwNotes += ("allow " + (Split-Path -Leaf $p))
        }
        foreach ($b in $blocks) { Remove-NetFirewallRule -Name $b.Name; $fwNotes += ("removed block rule '" + $b.DisplayName + "'") }
    } catch {
        $fwFail = $true
        $fwNotes += $_.Exception.Message
    }
    if ($fwFail) { Report "4 firewall" "FAIL" ($fwNotes -join "; ") } else { Report "4 firewall" "PASS" ($fwNotes -join "; ") }
}

# 5. Python (information only) --------------------------------------------------------
$pyInfo = "none found (not needed: PiEmulator.exe carries its own Python)"
try {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $v = & py -3 -c "import sys; print(sys.version.split()[0])" 2>$null
        if ($v) { $pyInfo = "py -3 = Python " + $v }
    }
    if ($pyInfo -like "none*") {
        $p = Get-Command python -ErrorAction SilentlyContinue
        if ($p -and $p.Source -notmatch "WindowsApps") {
            $v = & python -c "import sys; print(sys.version.split()[0])" 2>$null
            if ($v) { $pyInfo = "python = Python " + $v + " (" + $p.Source + ")" }
        }
    }
} catch { }
if ($pyInfo -match "Python (\d+)\.(\d+)") {
    if ([int]$Matches[1] -eq 3 -and [int]$Matches[2] -lt 8) { $pyInfo += "  - older than 3.8: use the exe, not the fallback script" }
}
Report "5 python" "PASS" $pyInfo

# 6. Self-test -------------------------------------------------------------------
if ($DryRun) {
    Would ("run '" + $exePath + " self-test' (offline: 127.0.0.1 and a fake Teensy; no board, no network)")
    Report "6 self-test" "PASS" "dry run (not run)"
} elseif (Test-Path $exePath) {
    $out = & $exePath self-test 2>&1
    $code = $LASTEXITCODE
    $out | ForEach-Object { Write-Host ("    " + $_) }
    if ($code -eq 0) { Report "6 self-test" "PASS" "PiEmulator.exe self-test (offline, 127.0.0.1)" }
    else { Report "6 self-test" "FAIL" ("PiEmulator.exe self-test exit code " + $code) }
} else {
    Report "6 self-test" "FAIL" ("PiEmulator.exe not found in " + $Here)
}

# 7. Desktop shortcut ----------------------------------------------------------------
if (-not $NoShortcut) {
    $desk = [Environment]::GetFolderPath("Desktop")
    $lnk = Join-Path $desk "Pi Emulator.lnk"
    $target = Join-Path $Here "Start Pi Emulator.cmd"
    if ($DryRun) {
        Would ("create shortcut " + $lnk + " -> " + $target)
        Report "7 desktop shortcut" "PASS" "dry run"
    } else {
        try {
            $ws = New-Object -ComObject WScript.Shell
            $s = $ws.CreateShortcut($lnk)
            $s.TargetPath = $target
            $s.WorkingDirectory = $Here
            $s.Save()
            # Collect Logs.cmd: plan-collect with a card-folder prompt (default D:\).
            $lnk2 = Join-Path $desk "Pi Emulator - Collect Logs.lnk"
            $s2 = $ws.CreateShortcut($lnk2)
            $s2.TargetPath = Join-Path $Here "Collect Logs.cmd"
            $s2.WorkingDirectory = $Here
            $s2.Save()
            Report "7 desktop shortcut" "PASS" ($lnk + "; " + $lnk2)
        } catch {
            Report "7 desktop shortcut" "FAIL" $_.Exception.Message
        }
    }
}

Finish
