$ErrorActionPreference = "Stop"
$pythonDir = Join-Path $PSScriptRoot "python"

Write-Host "Setting up embedded Python 3.8.10 runtime..."
if (!(Test-Path "$pythonDir\python.exe")) {
    New-Item -ItemType Directory -Path $pythonDir -Force | Out-Null
    $zipPath = "$env:TEMP\python-3.8.10-embed-amd64.zip"
    Write-Host "Downloading Python 3.8.10 embeddable zip..."
    curl.exe -L "https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-amd64.zip" -o $zipPath
    Write-Host "Extracting Python 3.8.10..."
    Expand-Archive -Path $zipPath -DestinationPath $pythonDir -Force
    Remove-Item $zipPath -Force
}

# Configure python38._pth
$pthFile = "$pythonDir\python38._pth"
if (Test-Path $pthFile) {
    $content = @"
python38.zip
.
Lib\site-packages
import site
"@
    Set-Content -Path $pthFile -Value $content
}

# Create site-packages directory
$sitePackages = "$pythonDir\Lib\site-packages"
New-Item -ItemType Directory -Path $sitePackages -Force | Out-Null

# Download get-pip.py and install psutil, wmi, pywin32 into embedded python
$getPip = "$env:TEMP\get-pip.py"
Write-Host "Downloading get-pip.py for Python 3.8..."
curl.exe -L "https://bootstrap.pypa.io/pip/3.8/get-pip.py" -o $getPip
Write-Host "Installing pip in embedded Python..."
& "$pythonDir\python.exe" $getPip --no-warn-script-location

Write-Host "Installing Python dependencies from requirements.txt..."
$reqFile = Join-Path $PSScriptRoot "requirements.txt"
if (Test-Path $reqFile) {
    & "$pythonDir\python.exe" -m pip install -r $reqFile --no-warn-script-location
} else {
    & "$pythonDir\python.exe" -m pip install psutil wmi pywin32 --no-warn-script-location
}

Write-Host "Testing embedded Python with dependencies..."
& "$pythonDir\python.exe" -c "import psutil, wmi, win32api; print('Embedded Python 3.8 verified successfully with psutil, wmi, win32api!')"
