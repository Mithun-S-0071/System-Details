$ErrorActionPreference = "Stop"
$env:Path = "$env:LOCALAPPDATA\Programs\nodejs;$env:Path"
$env:CSC_IDENTITY_AUTO_DISCOVERY = "false"

Write-Host "=========================================================="
Write-Host " Building Single Portable Executable (Windows 7 - 11)     "
Write-Host " Output Target: .\output\SystemDetails_v2.exe             "
Write-Host "=========================================================="

# 1. Ensure Code Signing Certificate is generated
powershell -ExecutionPolicy Bypass -File ".\create_codesign_cert.ps1"

# 2. Check embedded Python runtime
if (!(Test-Path ".\python\python.exe")) {
    Write-Host "Setting up embedded Python runtime..."
    powershell -ExecutionPolicy Bypass -File ".\setup_embedded_python.ps1"
}

Write-Host "Verifying embedded Python runtime..."
& ".\python\python.exe" -c "import psutil, wmi, win32api; print('Embedded Python runtime ready!')"

# 3. Clean only intermediate build files in output, preserving existing binaries
if (Test-Path ".\output\SystemDetails_v2.exe") {
    Remove-Item -Path ".\output\SystemDetails_v2.exe" -Force
}
Get-ChildItem -Path ".\output" -Filter "*.yml" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem -Path ".\output" -Filter "*.yaml" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem -Path ".\output" -Filter "*.blockmap" -ErrorAction SilentlyContinue | Remove-Item -Force

# 4. Build via electron-builder with portable target
Write-Host "Running electron-builder for Portable target (SystemDetails_v2.exe)..."
& ".\node_modules\.bin\electron-builder.cmd" --win portable

Start-Sleep -Seconds 2

# Clean temporary build descriptors
Get-ChildItem -Path ".\output" -Filter "*.yml" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem -Path ".\output" -Filter "*.yaml" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem -Path ".\output" -Filter "*.blockmap" -ErrorAction SilentlyContinue | Remove-Item -Force

# 5. Apply Authenticode signature using signtool (overlay-safe)
$portableExe = ".\output\SystemDetails_v2.exe"
if (Test-Path $portableExe) {
    Write-Host "Applying Authenticode Signature to $portableExe..."
    powershell -ExecutionPolicy Bypass -File ".\sign_binaries.ps1" -FilePath $portableExe

    Write-Host ""
    Write-Host "=========================================================="
    Write-Host " Updated Single Portable Executable Ready!                "
    Write-Host "=========================================================="
    $item = Get-Item $portableExe
    $sz = $item.Length / 1MB
    Write-Host ("Executable : {0}" -f $item.FullName)
    Write-Host ("File Size  : {0:N2} MB ({1} bytes)" -f $sz, $item.Length)
    $sig = Get-AuthenticodeSignature $item.FullName
    Write-Host ("Signer     : {0}" -f $sig.SignerCertificate.Subject)
    Write-Host ("Status     : {0}" -f $sig.Status)
    Write-Host "=========================================================="
} else {
    Write-Error "Failed to produce $portableExe"
}
