targetScope = 'resourceGroup'

param accountName string = 'llmmodelsathya'
param deploymentName string = 'gradient-gpt-6-1-sol'
@allowed([10])
param capacity int = 10

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource deployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: account
  name: deploymentName
  sku: { name: 'GlobalStandard', capacity: capacity }
  properties: {
    model: { format: 'OpenAI', name: 'gpt-6.1-sol', version: '2026-09-29' }
    raiPolicyName: 'Microsoft.DefaultV2'
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

output modelDeploymentName string = deployment.name
output modelName string = 'gpt-6.1-sol'
output modelVersion string = '2026-09-29'
output sku string = 'GlobalStandard'
output deploymentCapacity int = capacity
