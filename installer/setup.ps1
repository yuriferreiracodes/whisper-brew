# Install Python and the app packages next to the app. Safe to run again.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$app = Split-Path -Parent $PSScriptRoot
$work = Join-Path $app "setup-temp"
$log = Join-Path $app "setup.log"
$uvUrl = "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip"
$uvHash = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"

# Keep everything inside the app folder so that uninstalling removes it.
$env:UV_PYTHON_INSTALL_DIR = Join-Path $app "python"
$env:UV_CACHE_DIR = Join-Path $work "cache"
$env:UV_PYTHON_INSTALL_BIN = "0"
$env:UV_PYTHON_INSTALL_REGISTRY = "0"
$env:UV_NO_CONFIG = "1"

function Write-Log($text) {
    Write-Host $text
    "$(Get-Date -Format s) $text" | Out-File -Append -Encoding utf8 $log
}

function Invoke-Uv {
    # Windows PowerShell treats text on stderr as an error, and uv reports progress there.
    $ErrorActionPreference = "Continue"
    & (Join-Path $work "uv.exe") @args 2>&1 | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -ne 0) { throw "uv failed with code $LASTEXITCODE" }
}

try {
    New-Item -ItemType Directory -Force $work | Out-Null
    $zip = Join-Path $work "uv.zip"
    Write-Log "Whisper Brew: downloading the setup tool..."
    Invoke-WebRequest -UseBasicParsing $uvUrl -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $uvHash) { throw "The setup tool has the wrong hash" }
    Expand-Archive -Force $zip $work

    $venv = Join-Path $app ".venv"
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path $python)) {
        Write-Log "Whisper Brew: installing Python..."
        Invoke-Uv venv --managed-python --python 3.13.18 $venv
    }

    $packages = @("-r", (Join-Path $PSScriptRoot "requirements.txt"))
    if (Test-Path (Join-Path $env:SystemRoot "System32\nvcuda.dll")) {
        Write-Log "Whisper Brew: NVIDIA GPU found. Adding the CUDA packages (large download)..."
        $packages += @("-r", (Join-Path $PSScriptRoot "requirements-gpu.txt"))
    }
    Write-Log "Whisper Brew: installing packages. This can take a few minutes..."
    Invoke-Uv pip install --python $python --require-hashes --only-binary ":all:" @packages
    exit 0
} catch {
    Write-Log "$_"
    Start-Sleep -Seconds 5
    exit 1
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
