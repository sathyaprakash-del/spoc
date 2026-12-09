param(
    [ValidateSet('Validate','Deploy')][string]$Mode = 'Validate',
    [string]$SshPublicKeyPath = "$env:USERPROFILE/.ssh/id_ed25519.pub",
    [string]$OperatorIPv4,
    [string[]]$AdditionalOperatorIPv4s=@(),
    [ValidateSet('Standard_B2s','Standard_B2als_v2','Standard_B2as_v2','Standard_D2s_v5')][string]$VmSize = 'Standard_B2as_v2'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $repo
$subscription = 'dcc2aac6-e6ba-4f21-92aa-16ce37e462d8'
$group = 'rg-hack-prism'
if (-not $OperatorIPv4) { $OperatorIPv4 = (Invoke-RestMethod 'https://api.ipify.org' -TimeoutSec 20).Trim() }
$address = [System.Net.IPAddress]::Parse($OperatorIPv4)
if ($address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) { throw 'IPv4 required' }
foreach($ip in $AdditionalOperatorIPv4s) {
    if ([System.Net.IPAddress]::Parse($ip).AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {throw 'Additional operator must be one IPv4 address'}
}
$key = (Get-Content -LiteralPath $SshPublicKeyPath -Raw).Trim()
if ($key -notmatch '^ssh-(ed25519|rsa) ') { throw 'Expected a public SSH key' }
$parameters = @{ '$schema'='https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#'; contentVersion='1.0.0.0'; parameters=@{
    location=@{value='eastus'}; operatorCidr=@{value="$OperatorIPv4/32"}; sshPublicKey=@{value=$key}; vmSize=@{value=$VmSize}
    additionalOperatorCidrs=@{value=@($AdditionalOperatorIPv4s|ForEach-Object {"$_/32"})}
}}
$network=Get-Content .azure/network-access.local.json -Raw|ConvertFrom-Json
$parameters.parameters.vnetCidr=@{value=$network.vnetCidr}
$parameters.parameters.appSubnetCidr=@{value=$network.appSubnetCidr}
New-Item -ItemType Directory -Force .azure/artifacts | Out-Null
$parameters | ConvertTo-Json -Depth 8 | Set-Content .azure/artifacts/deployment.parameters.json
$common = @('--subscription',$subscription,'--resource-group',$group,'--template-file','infra/main.bicep','--parameters','@.azure/artifacts/deployment.parameters.json')
if ($Mode -eq 'Validate') {
    & az bicep build --file infra/main.bicep --outfile .azure/artifacts/main.json
    if ($LASTEXITCODE) { throw 'Bicep compilation failed' }
    & az deployment group validate @common --name gradient-sample-validation -o json > .azure/artifacts/validation.json
    if ($LASTEXITCODE) { throw 'ARM validation failed; no deployment attempted' }
    & az deployment group what-if @common --name gradient-sample-preview --no-pretty-print -o json > .azure/artifacts/what-if.json
    if ($LASTEXITCODE) { throw 'What-if failed; no deployment attempted' }
} else {
    $plan = Get-Content .azure/deployment-plan.md -Raw
    if ($plan -notmatch 'Status: Validated' -or -not (Test-Path .azure/artifacts/validation.json) -or -not (Test-Path .azure/artifacts/what-if.json)) { throw 'Validate and record proof before deploy' }
    & az deployment group create @common --name gradient-sample-hosting -o json > .azure/artifacts/deployment.json
    if ($LASTEXITCODE) { throw 'Provisioning failed; inspect Azure deployment operations before retry' }
    (Get-Content .azure/artifacts/deployment.json -Raw | ConvertFrom-Json).properties.outputs | ConvertTo-Json -Depth 8
}
