param([string]$Address='20.127.102.236', [string]$Vault='kvgrad7nh5lhizclxlm')
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $repo
$archive='.azure/artifacts/gradient-release.tar.gz'
$sha=(Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
$revision=(git rev-parse --short HEAD).Trim()
$release="$revision-$($sha.Substring(0,8))"
$identity="$env:USERPROFILE/.ssh/id_ed25519"
$options=@('-o','BatchMode=yes','-o','ConnectTimeout=20','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=.azure/artifacts/known_hosts','-i',$identity)
& scp @options $archive "gradientadmin@${Address}:/tmp/gradient-release.tar.gz"
if ($LASTEXITCODE) {throw 'Archive upload failed'}
& scp @options scripts/azure/bootstrap.sh "gradientadmin@${Address}:/tmp/gradient-bootstrap.sh"
if ($LASTEXITCODE) {throw 'Bootstrap upload failed'}
& ssh @options "gradientadmin@$Address" "echo '$sha  /tmp/gradient-release.tar.gz' | sha256sum -c -"
if ($LASTEXITCODE) {throw 'Archive transport digest mismatch'}
& ssh @options "gradientadmin@$Address" "sudo bash /tmp/gradient-bootstrap.sh /tmp/gradient-release.tar.gz $release $Vault" 2>&1 | Tee-Object -FilePath .azure/artifacts/bootstrap.log
if ($LASTEXITCODE) {throw 'Host bootstrap failed; inspect bootstrap.log'}
@{release=$release;sha256=$sha;address=$Address;vault=$Vault} | ConvertTo-Json | Set-Content .azure/artifacts/release.json
