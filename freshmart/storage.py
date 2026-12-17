"""Optional Azure Blob bronze archive; local raw archive always exists."""
import os


def upload_blob(data, digest, day, service, container):
    from azure.core.exceptions import ResourceExistsError
    blob = service.get_blob_client(container=container, blob=f"sales/{day}/{digest}.csv")
    try:
        blob.upload_blob(data, overwrite=False, metadata={"sha256": digest, "source": "freshmart-synthetic"})
        return "UPLOADED"
    except ResourceExistsError:
        # Metadata alone cannot prove equality if someone replaced the blob externally.
        if blob.download_blob().readall() != data:
            raise ValueError("Azure archive content mismatch") from None
        return "ALREADY_PRESENT"


def archive_if_configured(data, digest, day):
    account_url = os.getenv("AZURE_STORAGE_ACCOUNT_URL")
    if not account_url:
        return "LOCAL_ONLY"
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient
    with DefaultAzureCredential() as credential:
        with BlobServiceClient(account_url, credential=credential) as service:
            return upload_blob(data, digest, day, service, os.getenv("AZURE_STORAGE_CONTAINER", "freshmart-raw"))
