targetScope = 'resourceGroup'

@description('Name of the user-assigned managed identity used by GitHub Actions deployments.')
param name string

@description('Azure region for the identity.')
param location string

@description('GitHub Actions environment name used for deployment federation.')
@allowed(['development', 'production'])
param githubEnvironment string

@description('Name of the existing Function App the identity deploys to.')
param functionAppName string

var githubOrganizationId = '57942763'
var githubRepositoryId = '1422232799'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: name
  location: location
}

resource federatedCredential 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: identity
  name: 'github-actions'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: 'repo:The-Strategy-Unit@${githubOrganizationId}/openplan-api@${githubRepositoryId}:environment:${githubEnvironment}'
    audiences: [
      'api://AzureADTokenExchange'
    ]
  }
}

resource functionApp 'Microsoft.Web/sites@2025-03-01' existing = {
  name: functionAppName
}

var websiteContributorRole = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'de139f84-1756-47ae-9be6-808fbbe84772'
)

resource deploymentRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(functionApp.id, identity.id, websiteContributorRole)
  scope: functionApp
  properties: {
    roleDefinitionId: websiteContributorRole
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

output id string = identity.id
output clientId string = identity.properties.clientId
output principalId string = identity.properties.principalId
