param(
    [string]$Password = "Mithun0071",
    [string]$PfxPath = ".\certs\Mithun-S-0071.pfx",
    [string]$CerPath = ".\certs\Mithun-S-0071.cer"
)

$ErrorActionPreference = "Stop"

if (!(Test-Path ".\certs")) {
    New-Item -ItemType Directory -Path ".\certs" | Out-Null
}

Write-Host "Checking for existing certificate 'Mithun-S-0071'..."
$cert = Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -eq "CN=Mithun-S-0071" } | Select-Object -First 1

if (!$cert) {
    Write-Host "Creating new Code Signing certificate..."
    $cert = New-SelfSignedCertificate -Type CodeSigningCert `
        -Subject "CN=Mithun-S-0071" `
        -CertStoreLocation "Cert:\CurrentUser\My" `
        -HashAlgorithm SHA256 `
        -NotAfter (Get-Date).AddYears(10)
}

Write-Host "Certificate Thumbprint: $($cert.Thumbprint)"

# Export CER
Export-Certificate -Cert $cert -FilePath $CerPath -Force | Out-Null
Write-Host "CER Exported: $CerPath"

# Import to TrustedPublisher and TrustedPeople
Import-Certificate -FilePath $CerPath -CertStoreLocation Cert:\CurrentUser\TrustedPublisher | Out-Null
Import-Certificate -FilePath $CerPath -CertStoreLocation Cert:\CurrentUser\TrustedPeople | Out-Null
Write-Host "Imported to TrustedPublisher and TrustedPeople stores."

# Export PFX
$secPwd = ConvertTo-SecureString -String $Password -Force -AsPlainText
Export-PfxCertificate -Cert $cert -FilePath $PfxPath -Password $secPwd -Force | Out-Null
Write-Host "PFX Exported: $PfxPath"
Write-Host "Certificate setup completed successfully!"
