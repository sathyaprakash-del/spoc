targetScope = 'resourceGroup'

@description('Approved region; do not change without agreement.')
param location string = 'eastus'
param prefix string = 'gradient-sample'
@allowed(['Standard_B2s', 'Standard_B2als_v2', 'Standard_B2as_v2', 'Standard_D2s_v5'])
param vmSize string = 'Standard_B2as_v2'
@description('Single operator public IPv4 CIDR, never a wildcard.')
param operatorCidr string
param vnetCidr string
param appSubnetCidr string
@maxLength(16)
@description('Additional explicitly approved single-operator IPv4 /32 CIDRs, supplied from ignored local parameters.')
param additionalOperatorCidrs array = []
param sshPublicKey string
param adminUsername string = 'gradientadmin'
param workspaceName string = 'log-llmmodelsathya-wgukdavei3hzu'
param imageVersion string = 'latest'

var tags = { application: 'Gradient-Media-Studio', environment: 'sample', managedBy: 'bicep' }
var vaultName = 'kvgrad${uniqueString(resourceGroup().id)}'
var additionalSshRules = [for (cidr, i) in additionalOperatorCidrs: {
  name: 'AdditionalOperatorSSH${i}'
  properties: { priority: 120 + i * 2, protocol: 'Tcp', access: 'Allow', direction: 'Inbound', sourceAddressPrefix: cidr, sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '22' }
}]
var additionalHttpRules = [for (cidr, i) in additionalOperatorCidrs: {
  name: 'AdditionalOperatorHTTP${i}'
  properties: { priority: 121 + i * 2, protocol: 'Tcp', access: 'Allow', direction: 'Inbound', sourceAddressPrefix: cidr, sourcePortRange: '*', destinationAddressPrefix: '*', destinationPortRange: '80' }
}]
var additionalVaultIpRules = [for cidr in additionalOperatorCidrs: { value: cidr }]

resource nsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${prefix}-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: concat([
      {
        name: 'OperatorSSH'
        properties: {
          priority: 100
          protocol: 'Tcp'
          access: 'Allow'
          direction: 'Inbound'
          sourceAddressPrefix: operatorCidr
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '22'
        }
      }
      {
        name: 'OperatorHTTP'
        properties: {
          priority: 110
          protocol: 'Tcp'
          access: 'Allow'
          direction: 'Inbound'
          sourceAddressPrefix: operatorCidr
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '80'
        }
      }
      {
        name: 'DenyOtherInbound'
        properties: {
          priority: 200
          protocol: '*'
          access: 'Deny'
          direction: 'Inbound'
          sourceAddressPrefix: '*'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '*'
        }
      }
    ], additionalSshRules, additionalHttpRules)
  }
}
resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${prefix}-vnet'
  location: location
  tags: tags
  properties: { addressSpace: { addressPrefixes: [vnetCidr] } }
}
resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: vnet
  name: 'app'
  properties: {
    addressPrefix: appSubnetCidr
    networkSecurityGroup: { id: nsg.id }
    serviceEndpoints: [{ service: 'Microsoft.KeyVault' }]
    defaultOutboundAccess: false
  }
}
resource pip 'Microsoft.Network/publicIPAddresses@2024-05-01' = {
  name: '${prefix}-ip'
  location: location
  tags: tags
  sku: { name: 'Standard' }
  properties: { publicIPAllocationMethod: 'Static', publicIPAddressVersion: 'IPv4' }
}
resource nic 'Microsoft.Network/networkInterfaces@2024-05-01' = {
  name: '${prefix}-nic'
  location: location
  tags: tags
  properties: {
    ipConfigurations: [{
      name: 'primary'
      properties: {
        primary: true
        privateIPAllocationMethod: 'Dynamic'
        subnet: { id: subnet.id }
        publicIPAddress: { id: pip.id }
      }
    }]
  }
}
resource vm 'Microsoft.Compute/virtualMachines@2024-07-01' = {
  name: '${prefix}-vm'
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {
    hardwareProfile: { vmSize: vmSize }
    securityProfile: {
      securityType: 'TrustedLaunch'
      uefiSettings: { secureBootEnabled: true, vTpmEnabled: true }
    }
    osProfile: {
      computerName: 'gradient-sample'
      adminUsername: adminUsername
      linuxConfiguration: {
        disablePasswordAuthentication: true
        provisionVMAgent: true
        ssh: { publicKeys: [{ path: '/home/${adminUsername}/.ssh/authorized_keys', keyData: sshPublicKey }] }
        patchSettings: { patchMode: 'AutomaticByPlatform', assessmentMode: 'AutomaticByPlatform' }
      }
    }
    storageProfile: {
      imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: imageVersion }
      osDisk: {
        name: '${prefix}-os'
        createOption: 'FromImage'
        deleteOption: 'Detach'
        caching: 'ReadWrite'
        managedDisk: { storageAccountType: 'StandardSSD_LRS' }
      }
      dataDisks: [{
        name: '${prefix}-data'
        lun: 0
        diskSizeGB: 32
        createOption: 'Empty'
        deleteOption: 'Detach'
        caching: 'None'
        managedDisk: { storageAccountType: 'StandardSSD_LRS' }
      }]
    }
    networkProfile: { networkInterfaces: [{ id: nic.id, properties: { primary: true } }] }
    diagnosticsProfile: { bootDiagnostics: { enabled: true } }
  }
}
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: vaultName
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      bypass: 'None'
      defaultAction: 'Deny'
      virtualNetworkRules: [{ id: subnet.id }]
      ipRules: concat([{ value: operatorCidr }], additionalVaultIpRules)
    }
  }
}
// Administrator access material shares this vault. Never grant the application
// vault-wide secret read. Offline hosting needs no application secrets; future
// selected app secrets require a grant at each individual secret resource scope.
resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = { name: workspaceName }
resource dcr 'Microsoft.Insights/dataCollectionRules@2023-03-11' = {
  name: '${prefix}-dcr'
  location: location
  tags: tags
  properties: {
    dataSources: {
      performanceCounters: [{
        name: 'hostPerformance'
        streams: ['Microsoft-Perf']
        samplingFrequencyInSeconds: 60
        counterSpecifiers: ['Processor(*)\\% Processor Time', 'Memory(*)\\Available MBytes Memory', 'Logical Disk(*)\\% Free Space']
      }]
      syslog: [{ name: 'systemWarnings', streams: ['Microsoft-Syslog'], facilityNames: ['daemon', 'syslog'], logLevels: ['Warning', 'Error', 'Critical', 'Alert', 'Emergency'] }]
    }
    destinations: { logAnalytics: [{ name: 'existingLogs', workspaceResourceId: workspace.id }] }
    dataFlows: [
      { streams: ['Microsoft-Perf'], destinations: ['existingLogs'] }
      { streams: ['Microsoft-Syslog'], destinations: ['existingLogs'] }
    ]
  }
}
resource ama 'Microsoft.Compute/virtualMachines/extensions@2024-07-01' = {
  parent: vm
  name: 'AzureMonitorLinuxAgent'
  location: location
  properties: { publisher: 'Microsoft.Azure.Monitor', type: 'AzureMonitorLinuxAgent', typeHandlerVersion: '1.0', autoUpgradeMinorVersion: true, enableAutomaticUpgrade: true }
}
resource association 'Microsoft.Insights/dataCollectionRuleAssociations@2023-03-11' = {
  name: '${prefix}-monitoring'
  scope: vm
  properties: { dataCollectionRuleId: dcr.id }
}
resource recovery 'Microsoft.RecoveryServices/vaults@2023-08-01' = {
  name: '${prefix}-backup'
  location: location
  tags: tags
  sku: { name: 'Standard' }
  properties: { publicNetworkAccess: 'Enabled' }
}
resource backupStorage 'Microsoft.RecoveryServices/vaults/backupstorageconfig@2023-02-01' = {
  parent: recovery
  name: 'vaultstorageconfig'
  properties: { storageType: 'LocallyRedundant', storageTypeState: 'Locked' }
}
resource policy 'Microsoft.RecoveryServices/vaults/backupPolicies@2023-02-01' = {
  parent: recovery
  name: 'sample-enhanced-7-days'
  properties: {
    backupManagementType: 'AzureIaasVM'
    policyType: 'V2'
    instantRpRetentionRangeInDays: 2
    timeZone: 'UTC'
    schedulePolicy: { schedulePolicyType: 'SimpleSchedulePolicyV2', scheduleRunFrequency: 'Daily', dailySchedule: { scheduleRunTimes: ['2026-12-09T02:00:00Z'] } }
    retentionPolicy: { retentionPolicyType: 'LongTermRetentionPolicy', dailySchedule: { retentionTimes: ['2026-12-09T02:00:00Z'], retentionDuration: { count: 7, durationType: 'Days' } } }
  }
}
output vmName string = vm.name
output vmId string = vm.id
output publicIp string = pip.properties.ipAddress
output keyVaultName string = kv.name
output managedIdentity string = vm.identity.principalId
output backupVault string = recovery.name
output backupPolicy string = policy.name
