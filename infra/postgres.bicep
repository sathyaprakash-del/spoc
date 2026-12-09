targetScope = 'resourceGroup'
param location string = 'eastus2'
param serverName string = 'gradient-sample-pg-7nh5lh'
param dbVnetCidr string
param dbSubnetCidr string
param vmPrivateCidr string
@secure()
param adminPassword string
var tags = { application: 'Gradient-Media-Studio', environment: 'sample' }
resource appVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = { name: 'gradient-sample-vnet' }
resource nsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'gradient-postgres-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      { name: 'VMPostgres', properties: { priority: 100, direction: 'Inbound', access: 'Allow', protocol: 'Tcp', sourceAddressPrefix: vmPrivateCidr, sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '5432' } }
      { name: 'PostgresInternal', properties: { priority: 110, direction: 'Inbound', access: 'Allow', protocol: 'Tcp', sourceAddressPrefix: dbSubnetCidr, sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '5432' } }
      { name: 'DenyOtherInbound', properties: { priority: 300, direction: 'Inbound', access: 'Deny', protocol: '*', sourceAddressPrefix: '*', sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '*' } }
    ]
  }
}
resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'gradient-postgres-vnet'
  location: location
  tags: tags
  properties: { addressSpace: { addressPrefixes: [dbVnetCidr] } }
}
resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: vnet
  name: 'postgres'
  properties: {
    addressPrefix: dbSubnetCidr
    networkSecurityGroup: { id: nsg.id }
    delegations: [{ name: 'postgres', properties: { serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers' } }]
  }
}
resource toDb 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: appVnet
  name: 'to-gradient-postgres'
  properties: { remoteVirtualNetwork: { id: vnet.id }, allowVirtualNetworkAccess: true, allowForwardedTraffic: false, allowGatewayTransit: false, useRemoteGateways: false }
}
resource toApp 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: vnet
  name: 'to-gradient-app'
  properties: { remoteVirtualNetwork: { id: appVnet.id }, allowVirtualNetworkAccess: true, allowForwardedTraffic: false, allowGatewayTransit: false, useRemoteGateways: false }
}
resource dns 'Microsoft.Network/privateDnsZones@2024-06-01' = { name: 'gradient.private.postgres.database.azure.com', location: 'global' }
resource dbDns 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: dns
  name: 'postgres-vnet'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: vnet.id } }
}
resource appDns 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: dns
  name: 'app-vnet'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: appVnet.id } }
}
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
    network: { publicNetworkAccess: 'Disabled', delegatedSubnetResourceId: subnet.id, privateDnsZoneArmResourceId: dns.id }
  }
  dependsOn: [dbDns, appDns, toDb, toApp]
}
output hostname string = server.properties.fullyQualifiedDomainName
