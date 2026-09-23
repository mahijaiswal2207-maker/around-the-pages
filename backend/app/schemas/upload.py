from pydantic import BaseModel


class UploadSignature(BaseModel):
    """Everything the frontend needs to upload one file straight to Cloudinary.

    See app/services/cloudinary.py for how this is generated and why each of
    these fields has to be sent back to Cloudinary exactly as given.
    """

    signature: str
    timestamp: int
    api_key: str
    cloud_name: str
    folder: str
