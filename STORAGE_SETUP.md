# Dynamic Storage Service Setup

## Overview
The storage system now supports dynamic switching between localhost and multiple cloud providers based on admin configuration.

## Configuration Fields

### ✅ Sufficient Fields for All Major Providers

The updated `Config` model now includes fields for:

1. **AWS S3** - ✅ Fully supported
2. **Cloudflare R2** - ✅ Fully supported (S3-compatible)
3. **DigitalOcean Spaces** - ✅ Fully supported (S3-compatible)
4. **Google Cloud Storage** - ✅ Fully supported
5. **Azure Blob Storage** - ✅ Fully supported

### Configuration Examples

#### Localhost Storage
```python
file_storage_location = "localhost"
folder_name = "uploads"
```

#### AWS S3
```python
file_storage_location = "external"
file_storage_cloud_provider = "aws_s3"
cloud_provider_api_key = "YOUR_AWS_ACCESS_KEY_ID"
cloud_provider_secret_key = "YOUR_AWS_SECRET_ACCESS_KEY"
cloud_provider_bucket_name = "your-bucket-name"
cloud_provider_region = "us-east-1"
```

#### Cloudflare R2
```python
file_storage_location = "external"
file_storage_cloud_provider = "cloudflare_r2"
cloud_provider_api_key = "YOUR_R2_ACCESS_KEY_ID"
cloud_provider_secret_key = "YOUR_R2_SECRET_ACCESS_KEY"
cloud_provider_bucket_name = "your-bucket-name"
cloud_provider_endpoint_url = "https://YOUR_ACCOUNT_ID.r2.cloudflarestorage.com"
```

#### Google Cloud Storage
```python
file_storage_location = "external"
file_storage_cloud_provider = "google_cloud"
gcp_service_account_json = '{"type": "service_account", "project_id": "..."}'
gcp_project_id = "your-project-id"
cloud_provider_bucket_name = "your-bucket-name"
```

#### Azure Blob Storage
```python
file_storage_location = "external"
file_storage_cloud_provider = "azure_blob"
azure_account_name = "yourstorageaccount"
azure_account_key = "YOUR_ACCOUNT_KEY"
azure_container_name = "your-container-name"
# OR use connection string:
azure_connection_string = "DefaultEndpointsProtocol=https;AccountName=..."
```

## Required Dependencies

Add these to your `pyproject.toml`:

```toml
[tool.poetry.dependencies]
# Existing dependencies...

# Cloud storage (install only what you need)
boto3 = { version = "^1.28.0", optional = true }  # For AWS S3, Cloudflare R2, DigitalOcean
google-cloud-storage = { version = "^2.10.0", optional = true }  # For GCP
azure-storage-blob = { version = "^12.19.0", optional = true }  # For Azure

[tool.poetry.extras]
aws = ["boto3"]
gcp = ["google-cloud-storage"]
azure = ["azure-storage-blob"]
all-cloud = ["boto3", "google-cloud-storage", "azure-storage-blob"]
```

Install with:
```bash
# For AWS/Cloudflare/DigitalOcean
poetry add boto3

# For Google Cloud
poetry add google-cloud-storage

# For Azure
poetry add azure-storage-blob

# Or install all
poetry add boto3 google-cloud-storage azure-storage-blob
```

## How It Works

### 1. Admin selects storage in admin panel
The admin updates the `Config` document with desired storage settings.

### 2. File upload automatically uses correct storage
```python
# In routes.py
storage_service = get_storage_service(config)  # Returns appropriate service
file_url = storage_service.save_file(file_data, filename)
```

### 3. Factory pattern handles the switch
The `get_storage_service()` function checks:
- `config.file_storage_location` (localhost or external)
- `config.file_storage_cloud_provider` (which cloud provider)
- Returns the appropriate service instance

## API Usage

### Upload File
```bash
POST /files/upload
Content-Type: multipart/form-data

file: <binary data>
```

Response:
```json
{
  "filename": "uuid-generated-name.jpg",
  "url": "/uploads/uuid-generated-name.jpg",  // or cloud URL
  "original_filename": "myimage.jpg",
  "storage_location": "localhost",  // or "external"
  "cloud_provider": null  // or "aws_s3", "google_cloud", etc.
}
```

### Get File URL
```bash
GET /files/url/{filename}
```

### Delete File
```bash
DELETE /files/delete/{filename}
```

## Static File Serving (for Localhost)

In your `main.py`, add:
```python
from fastapi.staticfiles import StaticFiles

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
```

## Architecture Benefits

✅ **Single source of truth** - Config in database controls storage  
✅ **No code changes needed** - Switch providers via admin panel  
✅ **Easy to extend** - Add new providers by implementing `StorageService`  
✅ **Clean separation** - Business logic doesn't know about storage details  
✅ **Type safe** - Using Enums for provider selection
