# Optional Azure Blob archive

The Azure adapter is implemented and its SDK contract is tested with a fake client. A live Azure account/container has **not** been created or tested. The local demo and GitHub synthetic default do not require Azure. This optional extension can incur charges when deployed in an Azure account.

The Python adapter uses `DefaultAzureCredential` and `BlobServiceClient`, writes raw CSVs under `sales/YYYY-MM-DD/SHA256.csv`, and never overwrites an existing blob. If a blob already exists, it reads back and compares the bytes before accepting it as the same source. A configured archive failure blocks ingestion rather than silently losing the external bronze copy. Original bytes are also retained in the warehouse's `raw_files` table for this small dataset.

## Configure an existing account

Give the intended identity **Storage Blob Data Contributor** at the container or storage-account scope. Container/account-management rights are separate from blob data access. Create the private `freshmart-raw` container beforehand, then authenticate through an approved local Azure CLI login or workload identity.

```powershell
py -m pip install -r requirements-azure.txt
az login
$env:AZURE_STORAGE_ACCOUNT_URL = 'https://YOUR_ACCOUNT.blob.core.windows.net'
$env:AZURE_STORAGE_CONTAINER = 'freshmart-raw'
py run_pipeline.py run --date 2026-12-17
```

No connection string or account key is stored in the project. The optional Bicep template disables shared-key access, public blob access and HTTP, and requires TLS 1.2. Its public network endpoint still requires identity authorization; use private networking for a deployment that needs that additional restriction.

## Infrastructure template

`infra/azure_storage.bicep` creates a StorageV2 account and private container in an existing resource group. Review the deployment before running it:

```powershell
az deployment group what-if --resource-group YOUR_RESOURCE_GROUP --template-file infra/azure_storage.bicep --parameters storageAccountName=YOUR_UNIQUE_NAME
```

After reviewing account, region, cost and permissions, deploy using your account's normal process. This project does not grant roles automatically, create a subscription, configure a budget or deploy cloud resources.

## GitHub identity extension

The shipped overnight workflow does not enable Azure by default. To extend it, install `requirements-azure.txt`, use the official Azure login action with your configured federated identity, grant workflow `id-token: write`, set the account URL/container and appropriate identity environment variables. Configure the Azure federated credential to the exact repository/branch or environment. Do not put a storage key in workflow YAML. Verify one manual run uploads the expected hash-keyed blob before relying on it overnight.

This extension needs account-specific identity details and a real deployment check; supplied code alone is not evidence of a deployed Azure pipeline.

Official references:

- https://learn.microsoft.com/en-us/azure/storage/blobs/storage-blob-upload-python
- https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication/overview
- https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect
- https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts
