# laptop_setup.ps1 -- one-time setup of the bench laptop for the Pi emulator (WQ-076).
#
# Run ONCE, as administrator, from the PiEmulator folder:
#   Right-click PowerShell > Run as administrator, then
#   powershell -ExecutionPolicy Bypass -File .\laptop_setup.ps1
#
# Steps (each prints PASS or FAIL):
#   1. administrator rights
#   2. the wired Ethernet adapter (or -AdapterName "<name>")
#   3. static IPv4 192.168.1.100/24 on that adapter (the Pi's address; no gateway)
#   4. Windows Firewall rule: inbound UDP 5000 (Teensy telemetry)
#   5. the laptop's Python version, if any (information only: the exe needs none)
#   6. PiEmulator.exe self-test
#   7. desktop shortcut "Pi Emulator" -> "Start Pi Emulator.cmd"
#
# -DryRun prints what each step would change and changes nothing.
# -Revert sets the adapter back to DHCP and removes the firewall rule.
#
# Windows PowerShell 5.1 compatible.

param(
    [switch]$DryRun,
    [switch]$Revert,
    [string]$AdapterName = "",
    [switch]$NoShortcut
)

$ErrorActionPreference = "Stop"
$Ip = "192.168.1.100"
$Prefix = 24
$RuleName = "Pi Emulator UDP 5000 (WQ-076)"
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

Write-Host "Pi emulator laptop setup (WQ-076)$(if ($DryRun) { ' - DRY RUN, nothing is changed' })"
Write-Host ""

# 1. Administrator ---------------------------------------------------------------
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { Report "1 administrator" "PASS" "running elevated" }
elseif ($DryRun) { Report "1 administrator" "PASS" "not elevated (allowed in -DryRun; the real run needs 'Run as administrator')" }
else { Report "1 administrator" "FAIL" "right-click PowerShell > Run as administrator, then run this script again"; exit 1 }

# 2. Adapter ---------------------------------------------------------------------
$adapter = $null
try {
    if ($AdapterName) {
        $adapter = Get-NetAdapter -Name $AdapterName -ErrorAction Stop
    } else {
        $wired = @(Get-NetAdapter -Physical | Where-Object { $_.MediaType -eq "802.3" -and $_.Name -notmatch "Wi-?Fi|Wireless|Bluetooth" })
        if ($wired.Count -eq 1) { $adapter = $wired[0] }
        elseif ($wired.Count -eq 0) { Report "2 adapter" "FAIL" "no wired Ethernet adapter found (plug in the USB Ethernet dongle, or pass -AdapterName)" }
        else { Report "2 adapter" "FAIL" ("several wired adapters: " + (($wired | ForEach-Object { $_.Name }) -join ", ") + ". Pass -AdapterName <name>.") }
    }
} catch {
    Report "2 adapter" "FAIL" ("adapter '" + $AdapterName + "' not found: " + $_.Exception.Message)
}
if ($adapter) { Report "2 adapter" "PASS" ($adapter.Name + " (" + $adapter.InterfaceDescription + "), link " + $adapter.Status) }

# 3. Static address ---------------------------------------------------------------
if ($adapter) {
    $idx = $adapter.ifIndex
    $have = @(Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction SilentlyContinue)
    $ok = @($have | Where-Object { $_.IPAddress -eq $Ip -and $_.PrefixLength -eq $Prefix })
    if ($Revert) {
        if ($DryRun) { Would ("set " + $adapter.Name + " back to DHCP (remove " + $Ip + ")") ; Report "3 static address" "PASS" "dry run" }
        else {
            Remove-NetIPAddress -InterfaceIndex $idx -IPAddress $Ip -Confirm:$false -ErrorAction SilentlyContinue
            Set-NetIPInterface -InterfaceIndex $idx -Dhcp Enabled
            Report "3 static address" "PASS" ($adapter.Name + " is on DHCP again")
        }
    } elseif ($ok.Count -ge 1) {
        Report "3 static address" "PASS" ($Ip + "/" + $Prefix + " already set on " + $adapter.Name)
    } elseif ($DryRun) {
        Would ("disable DHCP on " + $adapter.Name + " and set " + $Ip + "/" + $Prefix + " with no gateway (now: " + (($have | ForEach-Object { $_.IPAddress + "/" + $_.PrefixLength }) -join ", ") + ")")
        Report "3 static address" "PASS" "dry run"
    } else {
        try {
            Set-NetIPInterface -InterfaceIndex $idx -Dhcp Disabled
            $have | Where-Object { $_.IPAddress -ne $Ip } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $idx -IPAddress $_.IPAddress -Confirm:$false -ErrorAction SilentlyContinue }
            New-NetIPAddress -InterfaceIndex $idx -IPAddress $Ip -PrefixLength $Prefix -ErrorAction Stop | Out-Null
            Report "3 static address" "PASS" ($Ip + "/" + $Prefix + " set on " + $adapter.Name)
        } catch {
            Report "3 static address" "FAIL" $_.Exception.Message
        }
    }
} else {
    Report "3 static address" "FAIL" "no adapter (step 2)"
}

# 4. Firewall --------------------------------------------------------------------
$rule = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
if ($Revert) {
    if ($DryRun) { Would ("remove the firewall rule '" + $RuleName + "'"); Report "4 firewall UDP 5000" "PASS" "dry run" }
    else { if ($rule) { Remove-NetFirewallRule -DisplayName $RuleName }; Report "4 firewall UDP 5000" "PASS" "rule removed" }
} elseif ($rule) {
    Report "4 firewall UDP 5000" "PASS" ("rule '" + $RuleName + "' exists")
} elseif ($DryRun) {
    Would ("add inbound firewall rule '" + $RuleName + "': UDP local port 5000, allow, all profiles")
    Report "4 firewall UDP 5000" "PASS" "dry run"
} else {
    try {
        New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Protocol UDP -LocalPort 5000 -Action Allow -Profile Any | Out-Null
        Report "4 firewall UDP 5000" "PASS" ("rule '" + $RuleName + "' added")
    } catch {
        Report "4 firewall UDP 5000" "FAIL" $_.Exception.Message
    }
}
if ($Revert) {
    Write-Host ""
    Write-Host "Revert done."
    exit 0
}

# 5. Python (information only) --------------------------------------------------------
$pyInfo = "none found (not needed: PiEmulator.exe carries its own Python)"
try {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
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
$exe = Join-Path $Here "PiEmulator.exe"
if (Test-Path $exe) {
    $out = & $exe self-test 2>&1
    $code = $LASTEXITCODE
    $out | ForEach-Object { Write-Host ("    " + $_) }
    if ($code -eq 0) { Report "6 self-test" "PASS" "PiEmulator.exe self-test" }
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
            Report "7 desktop shortcut" "PASS" $lnk
        } catch {
            Report "7 desktop shortcut" "FAIL" $_.Exception.Message
        }
    }
}

Write-Host ""
$fails = @($script:Results | Where-Object { $_[1] -eq "FAIL" })
if ($fails.Count -eq 0) { Write-Host "SETUP PASS"; exit 0 }
Write-Host ("SETUP FAIL (" + $fails.Count + " step(s))")
exit 1
