from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)

from app.dependencies import get_current_user
from app.model.user import User
from app.services.media import upload_post_media


router = APIRouter(
    prefix="/media",
    tags=["Media"],
)


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload post image or video",
)
async def upload_media(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Upload authenticated user's post media to Cloudinary."""

    try:
        return await upload_post_media(file)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Media upload failed. Please try again.",
        ) from exc