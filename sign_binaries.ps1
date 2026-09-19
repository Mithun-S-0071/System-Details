param(
    [string]$FilePath,
    [string]$PfxPath = ".\certs\Mithun-S-0071.pfx",
    [string]$Password = "Mithun0071"
)

$ErrorActionPreference = "Stop"

if (!(Test-Path $FilePath)) {
    Write-Warning "File not found: $FilePath"
    exit 0
}

$resolvedFilePath = (Resolve-Path $FilePath).Path
$resolvedPfxPath = (Resolve-Path $PfxPath).Path

Write-Host "Signing $resolvedFilePath with certificate 'Mithun-S-0071'..."

# Find signtool.exe (Microsoft standard for signing PE and NSIS executables)
$signtool = $null
$possibleSigntoolPaths = @(
    "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe",
    "C:\Program Files (x86)\Windows Kits\10\bin\*\x86\signtool.exe",
    "$env:LOCALAPPDATA\electron-builder\Cache\winCodeSign\*\windows-10\ia32\signtool.exe"
)

foreach ($pattern in $possibleSigntoolPaths) {
    $found = Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue | Select-Object -Last 1
    if ($found -and (Test-Path $found.FullName)) {
        $signtool = $found.FullName
        break
    }
}

if (!$signtool) {
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { $signtool = $cmd.Source }
}

if ($signtool) {
    Write-Host "Using SignTool: $signtool"
    # Attempt signing with timestamp; fall back without timestamp if offline
    $signed = $false
    try {
        & $signtool sign /f $resolvedPfxPath /p $Password /fd SHA256 /tr "http://timestamp.digicert.com" /td SHA256 $resolvedFilePath
        if ($LASTEXITCODE -eq 0) { $signed = $true }
    } catch {}

    if (!$signed) {
        Write-Host "Signing without remote timestamp..."
        & $signtool sign /f $resolvedPfxPath /p $Password /fd SHA256 $resolvedFilePath
    }
} else {
    Write-Host "SignTool not found, using Set-AuthenticodeSignature fallback..."
    $secPwd = ConvertTo-SecureString -String $Password -Force -AsPlainText
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($resolvedPfxPath, $secPwd)
    Set-AuthenticodeSignature -FilePath $resolvedFilePath -Certificate $cert -HashAlgorithm SHA256 | Out-Null
}

$sig = Get-AuthenticodeSignature -FilePath $resolvedFilePath
Write-Host "File: $resolvedFilePath"
Write-Host "Signature Status: $($sig.Status)"
Write-Host "Signer Subject: $($sig.SignerCertificate.Subject)"
