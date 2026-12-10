targetScope = 'resourceGroup'
param location string = 'eastus2'
param serverName string = 'gradient-sample-pg-7nh5lh'
param vmPrivateCidr string
@description('Only this approved VPN public IPv4 may connect through the public PostgreSQL endpoint.')
param vpnIPv4 string
@secure()
param adminPassword string
var tags = { application: 'Gradient-Media-Studio', environment: 'sample' }
// Legacy VNet integration resources are retained in Azure but no longer managed
// by this post-conversion template. Deploy in Incremental mode only.
resource server 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: serverName
  location: location
  tags: tags
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    createMode: 'Create'
    administratorLogin: 'gradientadmin'
    administratorLoginPassword: adminPassword
    authConfig: { activeDirectoryAuth: 'Disabled', passwordAuth: 'Enabled' }
    storage: { storageSizeGB: 32, autoGrow: 'Disabled', type: 'Premium_LRS' }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
    // After the approved VNet-to-Private-Link conversion, do not reattach a delegated subnet.
    network: { publicNetworkAccess: 'Enabled' }
  }
}
resource vpnFirewall 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2024-08-01' = {
  parent: server
  name: 'VpnOnly'
  properties: { startIpAddress: vpnIPv4, endIpAddress: vpnIPv4 }
}
module privateAccess './postgres-access.bicep' = {
  name: 'gradient-postgres-private-access'
  params: { serverName: server.name, vmPrivateCidr: vmPrivateCidr, includeEndpoint: true }
}
output hostname string = server.properties.fullyQualifiedDomainName
