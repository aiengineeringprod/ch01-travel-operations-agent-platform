// Azure deployment template for the Travel Operations Agent Platform (Chapter 01 companion project).
//
// Resources: Log Analytics, a Container Apps environment (Azure Monitor logging, no shared key),
// one user-assigned managed identity per Container App, a Key Vault (RBAC, purge protection) that holds
// the database URL, the JWT secret and the Azure OpenAI key, Container App secrets resolved from Key Vault
// by identity (no listKeys calls), Azure Database for PostgreSQL Flexible Server with the VECTOR
// (pgvector) extension allow-listed and TLS required, an Azure OpenAI account with a
// text-embedding-3-small deployment, and diagnostic settings for Key Vault and PostgreSQL.
//
// NOT DEPLOYED. Validated with `bicep build` only (see docs/production-readiness.md for what a real
// subscription still needs: VNet integration or private endpoints, Entra group-based RBAC for operators,
// backup restore test, WAF in front of the web app, and a secret-rotation runbook).

@description('Short prefix for resource names (lowercase letters and digits).')
@minLength(3)
@maxLength(12)
param namePrefix string = 'travelops'

@description('Azure region for all resources.')
param location string = resourceGroup().location

@description('Application environment. Use production for any non-demo deployment.')
@allowed([
  'production'
  'staging'
])
param appEnv string = 'production'

@description('Container images, published by your CI pipeline (not built here).')
param apiImage string
param mcpImage string
param webImage string

@description('PostgreSQL administrator login name.')
param pgAdminLogin string = 'travelops'

@secure()
@minLength(24)
@description('PostgreSQL administrator password. Stored in Key Vault as the database-url secret; never output.')
param pgAdminPassword string

@secure()
@minLength(32)
@description('JWT_SECRET required by the API settings guard in production. OIDC tokens are verified with JWKS, so this value never signs tokens.')
param jwtSecret string

@secure()
@minLength(32)
@description('Azure OpenAI key, supplied from the pipeline secret store. Stored in Key Vault; the template never reads it back.')
param azureOpenAiKey string

@description('OIDC issuer URL (must match the iss claim exactly).')
param oidcIssuer string

@description('OIDC JWKS endpoint used by FEATURE_OIDC_JWKS.')
param oidcJwksUrl string

@description('Azure OpenAI embedding deployment name.')
param embeddingDeploymentName string = 'text-embedding-3-small'

var suffix = uniqueString(resourceGroup().id)
var pgName = '${namePrefix}-pg-${suffix}'
var acaEnvName = '${namePrefix}-env-${suffix}'
var aoaiName = '${namePrefix}-aoai-${suffix}'
var logName = '${namePrefix}-log-${suffix}'
var kvName = take('${namePrefix}-kv-${suffix}', 24)
var databaseDbName = 'travel'
var databaseUrl = 'postgresql+psycopg://${pgAdminLogin}:${pgAdminPassword}@${pgName}.postgres.database.azure.com:5432/${databaseDbName}?sslmode=require'
var keyVaultSecretsUserRole = '4633458b-17de-408a-b874-0445c86b69e6'

// ---------------------------------------------------------------- logging
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

// ---------------------------------------------------------------- identities (one per Container App)
resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-api-id'
  location: location
}

resource mcpIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-mcp-id'
  location: location
}

resource webIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-web-id'
  location: location
}

// ---------------------------------------------------------------- Key Vault (secrets referenced by identity)
resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

resource secretDatabaseUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'database-url'
  properties: {
    value: databaseUrl
  }
}

resource secretJwt 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'jwt-secret'
  properties: {
    value: jwtSecret
  }
}

resource secretAoai 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'azure-openai-key'
  properties: {
    value: azureOpenAiKey
  }
}

resource apiCanReadSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: kv
  name: guid(kv.id, apiIdentity.id, keyVaultSecretsUserRole)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRole)
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource mcpCanReadSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: kv
  name: guid(kv.id, mcpIdentity.id, keyVaultSecretsUserRole)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRole)
    principalId: mcpIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'kv-to-log-analytics'
  scope: kv
  properties: {
    workspaceId: logs.id
    logs: [
      { categoryGroup: 'audit', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

// ---------------------------------------------------------------- Container Apps environment (no shared key)
resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
  }
}

// ---------------------------------------------------------------- PostgreSQL with pgvector and TLS
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: pgName
  location: location
  sku: {
    name: 'Standard_B2s'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: pgAdminLogin
    administratorLoginPassword: pgAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
    network: { publicNetworkAccess: 'Enabled' }
  }
}

// Allow-list pgvector so CREATE EXTENSION vector succeeds (the initial migration also runs it).
resource pgExtensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'azure.extensions'
  properties: {
    value: 'VECTOR'
    source: 'user-override'
  }
}

// TLS enforced for every client connection. The API also refuses a DATABASE_URL without sslmode=require.
resource pgTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'require_secure_transport'
  properties: {
    value: 'ON'
    source: 'user-override'
  }
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: pg
  name: databaseDbName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

resource pgDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'pg-to-log-analytics'
  scope: pg
  properties: {
    workspaceId: logs.id
    logs: [
      { categoryGroup: 'allLogs', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

// ---------------------------------------------------------------- Azure OpenAI embeddings (keys stay in Key Vault)
resource aoai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: aoaiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: aoaiName
    publicNetworkAccess: 'Enabled'
  }
}

resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aoai
  name: embeddingDeploymentName
  sku: {
    name: 'Standard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

// ---------------------------------------------------------------- Container Apps
resource apiApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-api'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${apiIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: {
        external: false
        targetPort: 8000
        transport: 'auto'
      }
      secrets: [
        { name: 'database-url', keyVaultUrl: secretDatabaseUrl.properties.secretUri, identity: apiIdentity.id }
        { name: 'jwt-secret', keyVaultUrl: secretJwt.properties.secretUri, identity: apiIdentity.id }
        { name: 'azure-openai-key', keyVaultUrl: secretAoai.properties.secretUri, identity: apiIdentity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'APP_ENV', value: appEnv }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'OIDC_ISSUER', value: oidcIssuer }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'FEATURE_OIDC_JWKS', value: 'on' }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: 'on' }
            { name: 'FEATURE_AZURE_OPENAI_EMBEDDINGS', value: 'on' }
            { name: 'FEATURE_PUBLIC_API_DOCS', value: 'off' }
            { name: 'FEATURE_PUBLIC_METRICS', value: 'off' }
            { name: 'AZURE_OPENAI_ENDPOINT', value: aoai.properties.endpoint }
            { name: 'AZURE_OPENAI_API_KEY', secretRef: 'azure-openai-key' }
            { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeploymentName }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
  dependsOn: [
    apiCanReadSecrets
  ]
}

resource mcpApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-mcp'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${mcpIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: {
        external: false
        targetPort: 9000
        transport: 'auto'
      }
      secrets: [
        { name: 'database-url', keyVaultUrl: secretDatabaseUrl.properties.secretUri, identity: mcpIdentity.id }
        { name: 'jwt-secret', keyVaultUrl: secretJwt.properties.secretUri, identity: mcpIdentity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'mcp'
          image: mcpImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'APP_ENV', value: appEnv }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'OIDC_ISSUER', value: oidcIssuer }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'FEATURE_OIDC_JWKS', value: 'on' }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: 'on' }
            { name: 'FEATURE_AZURE_OPENAI_EMBEDDINGS', value: 'off' }
            { name: 'MCP_BIND_PORT', value: '9000' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
  dependsOn: [
    mcpCanReadSecrets
  ]
}

resource webApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-web'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${webIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8080
        transport: 'auto'
      }
    }
    template: {
      containers: [
        {
          name: 'web'
          image: webImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output webUrl string = 'https://${webApp.properties.configuration.ingress.fqdn}'
output postgresServer string = pg.name
output keyVaultName string = kv.name
output openAiEndpoint string = aoai.properties.endpoint
