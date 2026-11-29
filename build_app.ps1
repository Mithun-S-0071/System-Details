$ErrorActionPreference = "Stop"

# Ensure Cargo, WinLibs MinGW, and NSIS are on PATH for this session
$cargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if (Test-Path $cargoBin) { $env:Path = "$cargoBin;$env:Path" }

$winLibsDirs = @(
    "$env:LOCALAPPDATA\Microsoft\WinGet\Links",
    "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin",
    "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.MSVCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin",
    "C:\ProgramData\mingw64\mingw64\bin"
)
foreach ($d in $winLibsDirs) {
    if (Test-Path $d) { $env:Path = "$d;$env:Path" }
}

$nsisDir = "$env:LOCALAPPDATA\Programs\NSIS"
if (Test-Path $nsisDir) { $env:Path = "$nsisDir;$env:Path" }
$progNsis = "C:\Program Files (x86)\NSIS"
if (Test-Path $progNsis) { $env:Path = "$progNsis;$env:Path" }

$appVersion = "1.1.2"
if ((Get-Content ".\Cargo.toml" -Raw) -match 'version\s*=\s*"([^"]+)"') {
    $appVersion = $Matches[1]
}

Write-Host "=========================================================="
Write-Host " Building SystemDetails v$appVersion (Unpacked, Portable & Setup)"
Write-Host " Output Directory: .\output\                              "
Write-Host "=========================================================="

# 1. Ensure Code Signing Certificate is generated
if (Test-Path ".\create_codesign_cert.ps1") {
    powershell -ExecutionPolicy Bypass -File ".\create_codesign_cert.ps1"
}

# 2. Check embedded Python runtime
if (!(Test-Path ".\python\python.exe")) {
    Write-Host "Setting up embedded Python runtime..."
    powershell -ExecutionPolicy Bypass -File ".\setup_embedded_python.ps1"
}

Write-Host "Verifying embedded Python runtime..."
& ".\python\python.exe" -c "import psutil, wmi, win32api; print('Embedded Python runtime ready!')"

# 3. Build main Rust release binary (SystemDetails.exe)
Write-Host "Compiling SystemDetails (Rust release build)..."
cargo build --release --bin SystemDetails
if ($LASTEXITCODE -ne 0) {
    throw "Cargo release build failed with exit code $LASTEXITCODE"
}

$builtExe = ".\target\release\SystemDetails.exe"
if (!(Test-Path $builtExe)) {
    throw "Expected compiled binary at $builtExe"
}

# 4. Prepare clean unpacked output directory
Write-Host "Assembling unpacked application in .\output\..."
if (Test-Path ".\output") {
    Remove-Item -Path ".\output\*" -Recurse -Force -ErrorAction SilentlyContinue
} else {
    New-Item -ItemType Directory -Path ".\output" -Force | Out-Null
}

Copy-Item -Path $builtExe -Destination ".\output\SystemDetails.exe" -Force
$wv2Loader = Get-ChildItem -Path ".\target\release\build\webview2-com-sys" -Filter "WebView2Loader.dll" -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match '\\x64\\' } |
    Select-Object -First 1
if ($wv2Loader) {
    Copy-Item -Path $wv2Loader.FullName -Destination ".\output\WebView2Loader.dll" -Force
}
Copy-Item -Path ".\src" -Destination ".\output\src" -Recurse -Force
Copy-Item -Path ".\backend" -Destination ".\output\backend" -Recurse -Force
Copy-Item -Path ".\python" -Destination ".\output\python" -Recurse -Force

# Clean Python bytecode caches from output copy
Get-ChildItem -Path ".\output\backend" -Filter "__pycache__" -Recurse -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force

# Sign unpacked SystemDetails.exe before packing into portable & installer
$outExe = ".\output\SystemDetails.exe"
if ((Test-Path ".\sign_binaries.ps1") -and (Test-Path ".\certs\Mithun-S-0071.pfx")) {
    Write-Host "Applying Authenticode Signature to $outExe..."
    powershell -ExecutionPolicy Bypass -File ".\sign_binaries.ps1" -FilePath $outExe
}

# 5. Build Portable Single Executable (SystemDetails_Portable_v$appVersion.exe)
Write-Host "Packing portable payload archive (.\target\portable_payload.tar.gz)..."
$pyScript = @"
import os, tarfile
out_dir = os.path.abspath('output')
dst = os.path.abspath(os.path.join('target', 'portable_payload.tar.gz'))
items = ['SystemDetails.exe', 'WebView2Loader.dll', 'src', 'backend', 'python']
with tarfile.open(dst, 'w:gz', compresslevel=6) as tf:
    for item in items:
        full = os.path.join(out_dir, item)
        if os.path.exists(full):
            tf.add(full, arcname=item)
print('Packed:', dst, os.path.getsize(dst))
"@
& ".\python\python.exe" -c $pyScript
if ($LASTEXITCODE -ne 0) {
    throw "Failed to create portable payload archive"
}

Write-Host "Compiling Portable Single Executable (SystemDetails_Portable_v$appVersion.exe)..."
cargo build --release --bin SystemDetails_Portable --features portable
if ($LASTEXITCODE -ne 0) {
    throw "Cargo portable build failed with exit code $LASTEXITCODE"
}

$portableOut = ".\output\SystemDetails_Portable_v$appVersion.exe"
Copy-Item -Path ".\target\release\SystemDetails_Portable.exe" -Destination $portableOut -Force
if ((Test-Path ".\sign_binaries.ps1") -and (Test-Path ".\certs\Mithun-S-0071.pfx")) {
    Write-Host "Applying Authenticode Signature to $portableOut..."
    powershell -ExecutionPolicy Bypass -File ".\sign_binaries.ps1" -FilePath $portableOut
}

# 6. Build Windows Installer via NSIS (SystemDetails_Setup_v$appVersion.exe)
$makensis = Get-Command makensis.exe -ErrorAction SilentlyContinue
if (!$makensis) {
    throw "makensis.exe not found in PATH or $nsisDir"
}

Write-Host "Building Windows Installer via NSIS (SystemDetails_Setup_v$appVersion.exe)..."
& $makensis.Source /V2 "/DAPP_VERSION_SHORT=$appVersion" "/DAPP_VERSION=$($appVersion).0" ".\installer.nsi"
if ($LASTEXITCODE -ne 0) {
    throw "NSIS installer build failed with exit code $LASTEXITCODE"
}

$setupOut = ".\output\SystemDetails_Setup_v$appVersion.exe"
if ((Test-Path ".\sign_binaries.ps1") -and (Test-Path ".\certs\Mithun-S-0071.pfx")) {
    Write-Host "Applying Authenticode Signature to $setupOut..."
    powershell -ExecutionPolicy Bypass -File ".\sign_binaries.ps1" -FilePath $setupOut
}

Write-Host ""
Write-Host "=========================================================="
Write-Host " All Build Artifacts Ready in .\output\                   "
Write-Host "=========================================================="
foreach ($f in @($outExe, $portableOut, $setupOut)) {
    if (Test-Path $f) {
        $item = Get-Item $f
        $sz = $item.Length / 1MB
        Write-Host ("{0,-34} : {1:N2} MB ({2} bytes)" -f $item.Name, $sz, $item.Length)
    }
}
Write-Host "Unpacked Assets                    : WebView2Loader.dll, src\, backend\, python\"
Write-Host "=========================================================="
