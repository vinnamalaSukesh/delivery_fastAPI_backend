from ...models.globals import Config
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from typing import List
import os
from uuid import uuid4
from fastapi.responses import FileResponse
from ....services.storage import get_storage_service

router = APIRouter(prefix="/files", tags=["files"])

@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...), 
    config: Config = Depends(Config.get_instance)
):
    """Upload a file using the configured storage service (localhost or cloud)"""
    try:
        # Get the appropriate storage service based on config
        storage_service = get_storage_service(config)
        
        # Generate unique filename
        file_extension = os.path.splitext(file.filename)[1]
        unique_filename = f"{uuid4()}{file_extension}"
        
        # Read file data
        file_data = await file.read()
        
        # Save file using the storage service
        file_url = storage_service.save_file(file_data, unique_filename)
        
        return {
            "filename": unique_filename,
            "url": file_url,
            "original_filename": file.filename,
            "storage_location": config.file_storage_location.value,
            "cloud_provider": config.file_storage_cloud_provider.value if config.file_storage_cloud_provider else None
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {str(e)}")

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