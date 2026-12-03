# build_exe.ps1 -- build the laptop Pi emulator executable and release folder (WQ-076).
#
# Windows PowerShell 5.1 compatible: no `&&`, no ternary, no null-coalescing.
#
# Produces, under -OutDir (default tools\pi_emulator\dist, gitignored):
#   PiEmulator\PiEmulator.exe          console executable + PiEmulator\_internal\ (--onedir:
#                                      one process, so a window close reaches the
#                                      program itself; a onefile build runs it as a child
#                                      of an unpacking parent process). No Python needed.
#   PiEmulator\Start Pi Emulator.cmd   the launcher the desktop shortcut opens
#   PiEmulator\Collect Logs.cmd        plan-collect with a card-folder prompt (default D:\)
#   PiEmulator\laptop_setup.ps1        the one-time setup script (run as administrator)
#   PiEmulator\LAPTOP_PI_EMULATOR.md   the operator checklist
#   PiEmulator\fallback\               the same code as a stdlib script (Python 3.8+)
#   PiEmulator_<version>.zip           the folder above, zipped
# The PyInstaller work files go to <OutDir>\build.  Nothing is written elsewhere.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\pi_emulator\build_exe.ps1 [-OutDir <dir>]

param(
    [string]$OutDir = "",
    # The interpreter with PyInstaller.  Default: <repo>\.venv_benchlog (as
    # tools\benchlog_analysis\build_exe.ps1).  A git worktree has no venv: pass
    # the main checkout's one.
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"

$PkgDir = $PSScriptRoot
if (-not $PkgDir) { $PkgDir = Split-Path -Parent $MyInvocation.MyCommand.Path }
$ToolsDir = (Resolve-Path (Join-Path $PkgDir "..")).Path
$RepoRoot = (Resolve-Path (Join-Path $PkgDir "..\..")).Path
if (-not $OutDir) { $OutDir = Join-Path $PkgDir "dist" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path

$VenvPython = $Python
if (-not $VenvPython) { $VenvPython = Join-Path $RepoRoot ".venv_benchlog\Scripts\python.exe" }
if (-not (Test-Path $VenvPython)) {
    Write-Host "ERROR: PyInstaller venv not found: $VenvPython"
    exit 1
}

$Version = (Select-String -Path (Join-Path $PkgDir "__init__.py") -Pattern '__version__ = "([^"]+)"').Matches[0].Groups[1].Value
$Release = Join-Path $OutDir "PiEmulator"
$WorkPath = Join-Path $OutDir "build"
$Cycles = Join-Path $RepoRoot "references\drive_cycles"
$Entry = Join-Path $PkgDir "__main__.py"
$NodesDir = Join-Path $ToolsDir "pi_ros_nodes"

Write-Host "Version:     $Version"
Write-Host "Out dir:     $OutDir"
Write-Host "Venv python: $VenvPython"

if (Test-Path $Release) { Remove-Item -Recurse -Force $Release }
# PyInstaller (--onedir) creates $Release itself.

# --- 1. PyInstaller -----------------------------------------------------------
# --paths tools             : resolves `pi_emulator` and `pi_command`
# --add-data                : the HIL profile export, the test plans (WQ-079) and the drive-cycle CSVs,
#                             under pi_emulator\ in the bundle (profiles.resource_dir())
$pyinstallerArgs = @(
    "-m", "PyInstaller",
    "--onedir",
    "--console",
    "--name", "PiEmulator",
    "--distpath", $OutDir,
    "--workpath", $WorkPath,
    "--specpath", $WorkPath,
    "--noconfirm",
    "--paths", $ToolsDir,
    "--hidden-import", "pi_command",
    "--hidden-import", "pi_emulator.app",
    "--hidden-import", "pi_emulator.selftest",
    "--hidden-import", "pi_emulator.correlate",
    "--hidden-import", "pi_emulator.usb",
    "--hidden-import", "pi_emulator.fake_teensy",
    # WQ-077 Laptop Live EMS: the live modules, and the stdlib modules the Pi
    # node files import (they are loaded from data files, so PyInstaller does
    # not see their imports).
    "--hidden-import", "pi_emulator.live",
    "--hidden-import", "pi_emulator.rosshim",
    "--hidden-import", "pi_emulator.rosbag_mcap",
    # WQ-079 Bench Test Plans
    "--hidden-import", "pi_emulator.plan",
    # WQ-082 Bench Plan Validity: the send-grid verdict
    "--hidden-import", "pi_emulator.grid",
    "--hidden-import", "pathlib",
    "--hidden-import", "importlib.util",
    "--add-data", ((Join-Path $PkgDir "data\hil_profiles.json") + ";pi_emulator\data"),
    "--add-data", ((Join-Path $PkgDir "data\test_plans.json") + ";pi_emulator\data"),
    "--add-data", ((Join-Path $Cycles "*.csv") + ";pi_emulator\drive_cycles"),
    "--add-data", ((Join-Path $NodesDir "*") + ";pi_ros_nodes")
)
# WQ-077: the SDP node needs numpy and scipy.  They are bundled only when the
# build interpreter has them; otherwise the menu marks live:sdp unavailable.
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"   # a native stderr line must not stop the build (PS 5.1)
& $VenvPython -c "import numpy, scipy.io" 2>$null
$hasScipy = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevEap
if ($hasScipy) {
    Write-Host "numpy and scipy found: live:sdp is included"
    $pyinstallerArgs += @("--hidden-import", "numpy", "--hidden-import", "scipy.io")
} else {
    Write-Host "numpy/scipy not in the build interpreter: live:sdp is unavailable in the exe"
}
$pyinstallerArgs += @($Entry)
& $VenvPython @pyinstallerArgs
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: PyInstaller failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}
$Exe = Join-Path $Release "PiEmulator.exe"
if (-not (Test-Path $Exe)) { Write-Host "ERROR: $Exe not found"; exit 1 }

# --- 2. Release folder --------------------------------------------------------
Copy-Item (Join-Path $PkgDir "laptop_setup.ps1") $Release
Copy-Item (Join-Path $PkgDir "Start Pi Emulator.cmd") $Release
Copy-Item (Join-Path $PkgDir "Collect Logs.cmd") $Release
Copy-Item (Join-Path $RepoRoot "docs\LAPTOP_PI_EMULATOR.md") $Release
$Fb = Join-Path $Release "fallback"
$FbPkg = Join-Path $Fb "pi_emulator"
New-Item -ItemType Directory -Force -Path (Join-Path $FbPkg "data") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $FbPkg "drive_cycles") | Out-Null
Copy-Item (Join-Path $ToolsDir "pi_command.py") $Fb
Get-ChildItem (Join-Path $PkgDir "*.py") | Where-Object { $_.Name -ne "export_hil_profiles.py" } | ForEach-Object { Copy-Item $_.FullName $FbPkg }
Copy-Item (Join-Path $PkgDir "data\hil_profiles.json") (Join-Path $FbPkg "data")
Copy-Item (Join-Path $PkgDir "data\test_plans.json") (Join-Path $FbPkg "data")
Copy-Item (Join-Path $Cycles "*.csv") (Join-Path $FbPkg "drive_cycles")
# WQ-077: the Pi node copies, next to pi_emulator\ (live.nodes_dir()).
$FbNodes = Join-Path $Fb "pi_ros_nodes"
New-Item -ItemType Directory -Force -Path $FbNodes | Out-Null
Get-ChildItem $NodesDir -File | ForEach-Object { Copy-Item $_.FullName $FbNodes }

# --- 3. Zip -------------------------------------------------------------------
$Zip = Join-Path $OutDir ("PiEmulator_" + $Version + ".zip")
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Compress-Archive -Path $Release -DestinationPath $Zip

$sizeMB = [math]::Round((Get-Item $Exe).Length / 1MB, 1)
$zipMB = [math]::Round((Get-Item $Zip).Length / 1MB, 1)
Write-Host ""
Write-Host "Build succeeded:"
Write-Host "  $Exe  ($sizeMB MB)"
Write-Host "  $Zip  ($zipMB MB)"
exit 0
