targetScope = 'resourceGroup'

param serverName string = 'gradient-sample-pg-7nh5lh'
param appVnetName string = 'gradient-sample-vnet'
param location string = 'eastus'
param endpointSubnetCidr string = '10.91.2.0/28'
param vmPrivateCidr string
// Create the subnet and DNS before migration; enable the endpoint after migration.
param includeEndpoint bool = false

var tags = { application: 'Gradient-Media-Studio', environment: 'sample' }
resource server 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' existing = { name: serverName }
resource appVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = { name: appVnetName }
resource endpointNsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'gradient-postgres-endpoint-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'VMPostgres'
        properties: { priority: 100, direction: 'Inbound', access: 'Allow', protocol: 'Tcp', sourceAddressPrefix: vmPrivateCidr, sourcePortRange: '*', destinationAddressPrefix: endpointSubnetCidr, destinationPortRange: '5432' }
      }
      {
        name: 'DenyOtherInbound'
        properties: { priority: 300, direction: 'Inbound', access: 'Deny', protocol: '*', sourceAddressPrefix: '*', sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '*' }
      }
    ]
  }
}
resource endpointSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: appVnet
  name: 'postgres-private-endpoints'
  properties: {
    addressPrefix: endpointSubnetCidr
    privateEndpointNetworkPolicies: 'Enabled'
    networkSecurityGroup: { id: endpointNsg.id }
  }
}
resource privateDns 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'privatelink.postgres.database.azure.com'
  location: 'global'
  tags: tags
}
resource appDns 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: privateDns
  name: 'gradient-app-vnet'
  location: 'global'
  properties: { registrationEnabled: false, resolutionPolicy: 'Default', virtualNetwork: { id: appVnet.id } }
}
resource endpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = if (includeEndpoint) {
  name: 'gradient-postgres-private-endpoint'
  location: location
  tags: tags
  properties: {
    subnet: { id: endpointSubnet.id }
    privateLinkServiceConnections: [
      { name: 'postgres', properties: { privateLinkServiceId: server.id, groupIds: ['postgresqlServer'] } }
    ]
  }
}
resource dnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = if (includeEndpoint) {
  parent: endpoint
  name: 'default'
  properties: { privateDnsZoneConfigs: [{ name: 'postgres', properties: { privateDnsZoneId: privateDns.id } }] }
}
output subnetId string = endpointSubnet.id
output privateDnsZoneId string = privateDns.id
