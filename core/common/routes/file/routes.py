from ...models.globals import Config, ServerLocation, CloudProvider
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import List
import os
from uuid import uuid4
from ....services.storage import get_storage_service

router = APIRouter(prefix="/files", tags=["files"])

class FileUploadRequest(BaseModel):
    filename: str
    content_type: str = "application/octet-stream"

@router.post("/upload")
async def upload_file(
    payload: FileUploadRequest,
    config: Config = Depends(Config.get_instance), 
    request: Request = None
):
    """Generate a temporary URL to upload a file directly from the frontend."""
    try:
        storage_service = get_storage_service(config)
        if not storage_service:
            return HTTPException(status_code=500, detail="Storage service not configured")
        if config.file_storage_location == ServerLocation.LOCALHOST and not config.folder_name:
            return HTTPException(status_code=500, detail="Local storage folder name not configured")
        if config.file_storage_location != ServerLocation.LOCALHOST and not config.file_storage_cloud_provider:
            return HTTPException(status_code=500, detail="Cloud storage provider not configured")
        if config.file_storage_location == ServerLocation.LOCALHOST:
            unique_id = str(uuid4())
            redis = request.app.state.redis

            # Store the expected filename tied to this UUID in Redis
            await redis.setex(f"file_upload:{unique_id}", 3600, payload.filename)
            
            # Return a "fake" presigned URL pointing to our local PUT endpoint
            base_url = str(request.base_url).rstrip("/")
            upload_url = f"{base_url}/api/files/local-upload/{unique_id}"
            return {"upload_url": upload_url, "expires_in": 3600, "method": "PUT"}
            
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
                
                sas_token = generate_blob_sas(
                    account_name=config.azure_account_name,
                    container_name=config.azure_container_name,
                    blob_name=payload.filename,
                    account_key=config.azure_account_key,
                    permission=BlobSasPermissions(write=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=1)
                )
                url = f"https://{config.azure_account_name}.blob.core.windows.net/{config.azure_container_name}/{payload.filename}?{sas_token}"
                return {"upload_url": url, "expires_in": 3600, "method": "PUT"}
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/local-upload/{uuid}")
async def local_upload(
    uuid: str,
    request: Request,
    file: UploadFile = File(...),
    config: Config = Depends(Config.get_instance)
):
    """Emulates a cloud presigned upload URL by accepting a PUT request locally."""
    try:
        redis = request.app.state.redis
        filename = await redis.get(f"file_upload:{uuid}")
        
        if not filename:
            raise HTTPException(status_code=403, detail="Invalid or expired upload token")
            
        storage_service = get_storage_service(config)
        file_data = await file.read() 
        file_url = storage_service.save_file(file_data, filename)
        
        # Invalidate token so it can only be used once
        await redis.delete(f"file_upload:{uuid}")
        
        return {
            "message": "File uploaded successfully",
            "file_url": file_url
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File saving failed: {str(e)}")

@router.delete("/delete/{filename}")
async def delete_file(
    filename: str,
    config: Config = Depends(Config.get_instance)
):
    """Delete a file using the configured storage service"""
    try:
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
        storage_service = get_storage_service(config)
        file_url = storage_service.get_file_url(filename)
        
        return {
            "filename": filename,
            "url": file_url
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get file URL: {str(e)}")