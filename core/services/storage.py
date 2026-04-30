from ...models.globals import Config, ServerLocation, CloudProvider
from ..config import settings
import os
from pathlib import Path
from abc import ABC, abstractmethod
from typing import Optional

class StorageService(ABC):
    """Abstract base class for storage services"""
    
    @abstractmethod
    def save_file(self, file_data: bytes, filename: str) -> str:
        """Save file and return the file URL/path"""
        pass
    
    @abstractmethod
    def get_file_url(self, filename: str) -> str:
        """Get the URL to access the file"""
        pass
    
    @abstractmethod
    def delete_file(self, filename: str) -> bool:
        """Delete a file"""
        pass

class LocalhostService(StorageService):
    def __init__(self, config: Config):
        self.config = config
        server_root = Path(__file__).parent.parent.parent
        folder_name = self.config.folder_name or 'uploads'
        
        self.path = os.path.join(server_root, folder_name)
        self.folder_name = folder_name
        
        if not os.path.exists(self.path):
            os.makedirs(self.path, exist_ok=True)
            print(f"Created folder: {self.path}")
        else:
            print(f"Folder already exists: {self.path}")

    def save_file(self, file_data: bytes, filename: str) -> str:
        os.makedirs(self.path, exist_ok=True)
        file_path = os.path.join(self.path, filename)
        with open(file_path, "wb") as f:
            f.write(file_data)
        return f"/{self.folder_name}/{filename}"
    
    def get_file_url(self, filename: str) -> str:
        return f"/{self.folder_name}/{filename}"
    
    def delete_file(self, filename: str) -> bool:
        file_path = os.path.join(self.path, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
        return False

class AWSS3Service(StorageService):
    def __init__(self, config: Config):
        self.config = config
        # Initialize AWS S3 client here using credentials from config
        try:
            import boto3
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=config.cloud_provider_api_key,
                aws_secret_access_key=config.cloud_provider_secret_key,
                region_name=config.cloud_provider_region,
                endpoint_url=config.cloud_provider_endpoint_url  # For S3-compatible services
            )
            self.bucket_name = config.cloud_provider_bucket_name
        except ImportError:
            raise Exception("boto3 is required for AWS S3. Install it with: pip install boto3")

    def save_file(self, file_data: bytes, filename: str) -> str:
        self.s3_client.put_object(
            Bucket=self.bucket_name,
            Key=filename,
            Body=file_data
        )
        return self.get_file_url(filename)
    
    def get_file_url(self, filename: str) -> str:
        # Generate public URL or presigned URL
        if self.config.cloud_provider_endpoint_url:
            # For S3-compatible services with custom endpoint
            return f"{self.config.cloud_provider_endpoint_url}/{self.bucket_name}/{filename}"
        else:
            # Standard AWS S3 URL
            region = self.config.cloud_provider_region or "us-east-1"
            return f"https://{self.bucket_name}.s3.{region}.amazonaws.com/{filename}"
    
    def delete_file(self, filename: str) -> bool:
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=filename)
            return True
        except Exception as e:
            print(f"Error deleting file: {e}")
            return False

class GoogleCloudStorageService(StorageService):
    def __init__(self, config: Config):
        self.config = config
        try:
            from google.cloud import storage
            import json
            
            # Load service account from JSON string
            service_account_info = json.loads(config.gcp_service_account_json)
            self.client = storage.Client.from_service_account_info(service_account_info)
            self.bucket = self.client.bucket(config.cloud_provider_bucket_name)
        except ImportError:
            raise Exception("google-cloud-storage is required. Install it with: pip install google-cloud-storage")

    def save_file(self, file_data: bytes, filename: str) -> str:
        blob = self.bucket.blob(filename)
        blob.upload_from_string(file_data)
        return self.get_file_url(filename)
    
    def get_file_url(self, filename: str) -> str:
        return f"https://storage.googleapis.com/{self.bucket.name}/{filename}"
    
    def delete_file(self, filename: str) -> bool:
        try:
            blob = self.bucket.blob(filename)
            blob.delete()
            return True
        except Exception as e:
            print(f"Error deleting file: {e}")
            return False

class AzureBlobStorageService(StorageService):
    def __init__(self, config: Config):
        self.config = config
        try:
            from azure.storage.blob import BlobServiceClient
            
            if config.azure_connection_string:
                self.blob_service_client = BlobServiceClient.from_connection_string(
                    config.azure_connection_string
                )
            else:
                account_url = f"https://{config.azure_account_name}.blob.core.windows.net"
                from azure.storage.blob import BlobServiceClient
                self.blob_service_client = BlobServiceClient(
                    account_url=account_url,
                    credential=config.azure_account_key
                )
            
            self.container_name = config.azure_container_name or config.cloud_provider_bucket_name
            self.container_client = self.blob_service_client.get_container_client(self.container_name)
            
            # Create container if it doesn't exist
            if not self.container_client.exists():
                self.container_client.create_container()
        except ImportError:
            raise Exception("azure-storage-blob is required. Install it with: pip install azure-storage-blob")

    def save_file(self, file_data: bytes, filename: str) -> str:
        blob_client = self.container_client.get_blob_client(filename)
        blob_client.upload_blob(file_data, overwrite=True)
        return self.get_file_url(filename)
    
    def get_file_url(self, filename: str) -> str:
        return f"https://{self.config.azure_account_name}.blob.core.windows.net/{self.container_name}/{filename}"
    
    def delete_file(self, filename: str) -> bool:
        try:
            blob_client = self.container_client.get_blob_client(filename)
            blob_client.delete_blob()
            return True
        except Exception as e:
            print(f"Error deleting file: {e}")
            return False

def get_storage_service(config: Config) -> StorageService:
    """Factory function to get the appropriate storage service based on config"""
    
    if config.file_storage_location == ServerLocation.LOCALHOST:
        return LocalhostService(config)
    
    elif config.file_storage_location == ServerLocation.EXTERNAL:
        if not config.file_storage_cloud_provider:
            raise ValueError("Cloud provider not specified in config")
        
        if config.file_storage_cloud_provider == CloudProvider.AWS_S3:
            return AWSS3Service(config)
        
        elif config.file_storage_cloud_provider == CloudProvider.CLOUDFLARE_R2:
            # Cloudflare R2 is S3-compatible, uses same service
            return AWSS3Service(config)
        
        elif config.file_storage_cloud_provider == CloudProvider.DIGITAL_OCEAN:
            # DigitalOcean Spaces is S3-compatible
            return AWSS3Service(config)
        
        elif config.file_storage_cloud_provider == CloudProvider.GOOGLE_CLOUD:
            return GoogleCloudStorageService(config)
        
        elif config.file_storage_cloud_provider == CloudProvider.AZURE_BLOB:
            return AzureBlobStorageService(config)
        
        else:
            raise ValueError(f"Unsupported cloud provider: {config.file_storage_cloud_provider}")
    
    else:
        raise ValueError(f"Unsupported storage location: {config.file_storage_location}")