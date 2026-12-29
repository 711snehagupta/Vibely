import logging

import cloudinary
import cloudinary.uploader

from fastapi import UploadFile
from starlette.concurrency import run_in_threadpool

from app.config import get_settings


logger = logging.getLogger(__name__)

MAX_IMAGE_SIZE = 10 * 1024 * 1024
MAX_VIDEO_SIZE = 100 * 1024 * 1024

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
}

ALLOWED_VIDEO_TYPES = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
}


async def upload_post_media(file: UploadFile) -> dict:
    """Upload an image or video to Cloudinary."""

    content_type = (file.content_type or "").lower()

    if content_type in ALLOWED_IMAGE_TYPES:
        media_type = "image"
        max_size = MAX_IMAGE_SIZE

    elif content_type in ALLOWED_VIDEO_TYPES:
        media_type = "video"
        max_size = MAX_VIDEO_SIZE

    else:
        raise ValueError("Unsupported image or video format.")

    content = await file.read()

    if not content:
        raise ValueError("The selected file is empty.")

    if len(content) > max_size:
        raise ValueError(
            f"{media_type.capitalize()} exceeds the allowed size limit."
        )

    await file.seek(0)

    settings = get_settings()

    if not all([
        settings.CLOUDINARY_CLOUD_NAME,
        settings.CLOUDINARY_API_KEY,
        settings.CLOUDINARY_API_SECRET,
    ]):
        raise RuntimeError("Cloudinary configuration is missing.")

    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )

    try:
        result = await run_in_threadpool(
            cloudinary.uploader.upload,
            file.file,
            folder="vibely/posts",
            resource_type="auto",
            overwrite=False,
            unique_filename=True,
        )

        return {
            "media_url": result["secure_url"],
            "media_type": media_type,
            "public_id": result["public_id"],
            "resource_type": result["resource_type"],
            "format": result.get("format"),
            "bytes": result.get("bytes"),
        }

    except Exception as exc:
        logger.exception("Cloudinary media upload failed.")
        raise RuntimeError("Unable to upload media.") from exc

    finally:
        await file.close()