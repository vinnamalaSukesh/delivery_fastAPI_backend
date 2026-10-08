from ...models.globals import Config, ServerLocation, CloudProvider
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
import os

router = APIRouter(prefix="/files", tags=["files"])

class FileUploadRequest(BaseModel):
    filename: str
    content_type: str = "application/octet-stream"

@router.post("/upload")
async def upload_file(
    payload: FileUploadRequest,
    config: Config = Depends(Config.get_instance),
):
    """Generate a presigned URL to upload a file directly from the frontend."""
    try:
        if config.file_storage_location == ServerLocation.DOCKER:
            import boto3

            endpoint = os.environ.get('MINIO_ENDPOINT', 'http://localhost:9000')
            public_endpoint = os.environ.get('MINIO_PUBLIC_ENDPOINT', endpoint)
            access_key = os.environ.get('MINIO_ACCESS_KEY', 'minioadmin')
            secret_key = os.environ.get('MINIO_SECRET_KEY', 'minioadmin123')
            bucket_name = os.environ.get('MINIO_BUCKET', 'uploads')

            s3_client = boto3.client(
                's3',
                endpoint_url=endpoint,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name='us-east-1',
            )
            url = s3_client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': bucket_name,
                    'Key': payload.filename,
                    'ContentType': payload.content_type,
                },
                ExpiresIn=3600,
            )
            # Replace internal Docker endpoint with public-facing endpoint
            if public_endpoint != endpoint:
                url = url.replace(endpoint, public_endpoint)

            return {"upload_url": url, "expires_in": 3600, "method": "PUT"}

        if config.file_storage_location == ServerLocation.EXTERNAL:
            if config.file_storage_cloud_provider in [CloudProvider.AWS_S3, CloudProvider.CLOUDFLARE_R2, CloudProvider.DIGITAL_OCEAN]:
                import boto3
                s3_client = boto3.client(
                    's3',
                    endpoint_url=config.cloud_provider_endpoint_url if config.file_storage_cloud_provider != CloudProvider.AWS_S3 else None,
                    aws_access_key_id=config.cloud_provider_api_key,
                    aws_secret_access_key=config.cloud_provider_secret_key,
                    region_name=config.cloud_provider_region
                )
                url = s3_client.generate_presigned_url(
                    'put_object',
                    Params={
                        'Bucket': config.cloud_provider_bucket_name,
                        'Key': payload.filename,
                        'ContentType': payload.content_type
                    },
                    ExpiresIn=3600
                )
                return {"upload_url": url, "expires_in": 3600, "method": "PUT"}

            elif config.file_storage_cloud_provider == CloudProvider.GOOGLE_CLOUD:
                from google.cloud import storage
                import json
                from google.oauth2 import service_account

                credentials = service_account.Credentials.from_service_account_info(
                    json.loads(config.gcp_service_account_json)
                )
                client = storage.Client(credentials=credentials, project=config.gcp_project_id)
                bucket = client.bucket(config.cloud_provider_bucket_name)
                blob = bucket.blob(payload.filename)

                url = blob.generate_signed_url(
                    version="v4", expiration=3600, method="PUT", content_type=payload.content_type
                )
                return {"upload_url": url, "expires_in": 3600, "method": "PUT"}

            elif config.file_storage_cloud_provider == CloudProvider.AZURE_BLOB:
                from azure.storage.blob import generate_blob_sas, BlobSasPermissions
                from datetime import datetime, timedelta, timezone

                azure_container = config.azure_container_name or config.cloud_provider_bucket_name
                sas_token = generate_blob_sas(
                    account_name=config.azure_account_name,
                    container_name=azure_container,
                    blob_name=payload.filename,
                    account_key=config.azure_account_key,
                    permission=BlobSasPermissions(write=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=1)
                )
                url = f"https://{config.azure_account_name}.blob.core.windows.net/{azure_container}/{payload.filename}?{sas_token}"
                return {"upload_url": url, "expires_in": 3600, "method": "PUT"}

            elif config.file_storage_cloud_provider == CloudProvider.CLOUDINARY:
                import hashlib
                import time

                timestamp = int(time.time())
                params_to_sign = f"timestamp={timestamp}{config.cloud_provider_secret_key}"
                signature = hashlib.sha1(params_to_sign.encode()).hexdigest()

                upload_url = f"https://api.cloudinary.com/v1_1/{config.cloudinary_cloud_name}/auto/upload"
                return {
                    "upload_url": upload_url,
                    "expires_in": 3600,
                    "method": "POST",
                    "timestamp": timestamp,
                    "signature": signature,
                    # The public key that pairs with the secret above, so clients don't need their own copy.
                    "api_key": config.cloud_provider_api_key,
                }

    except HTTPException:
        raise
    except Exception as e:
        print(f"File upload error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/delete/{filename}")
async def delete_file(
    filename: str,
    config: Config = Depends(Config.get_instance)
):
    """Delete a file using the configured storage service"""
    try:
        from ....services.storage import get_storage_service
        storage_service = get_storage_service(config)
        success = storage_service.delete_file(filename)

        if success:
            return {"message": f"File {filename} deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail="File not found")

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File deletion failed: {str(e)}")

@router.get("/url/{filename}")
async def get_file_url(
    filename: str,
    config: Config = Depends(Config.get_instance)
):
    """Get the URL for a file"""
    try:
        from ....services.storage import get_storage_service
        storage_service = get_storage_service(config)
        file_url = storage_service.get_file_url(filename)

        return {
            "filename": filename,
            "url": file_url
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get file URL: {str(e)}")