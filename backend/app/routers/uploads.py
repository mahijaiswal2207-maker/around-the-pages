"""Signs direct-to-Cloudinary uploads for highlight photos. See app/services/cloudinary.py."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.deps import get_current_user
from app.schemas.upload import UploadSignature
from app.services import cloudinary

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post(
    "/signature",
    response_model=UploadSignature,
    # Any signed-in member can ask for a signature; requiring *some* valid user
    # (not group membership) keeps this from being a free signing oracle for
    # our Cloudinary account, matching how POST /books works. The real
    # authorization happens afterwards, when the resulting image_url is saved
    # onto a specific pick via POST /picks/{pick_id}/highlights.
    dependencies=[Depends(get_current_user)],
)
def get_upload_signature(settings: Settings = Depends(get_settings)) -> dict:
    try:
        return cloudinary.sign_upload(settings)
    except cloudinary.CloudinaryNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Photo uploads aren't set up on this server yet "
            "(CLOUDINARY_CLOUD_NAME / CLOUDINARY_API_KEY / CLOUDINARY_API_SECRET).",
        ) from exc
