"""Safe image upload. The user's filename is never used to store the file."""
import os
import uuid

from flask import current_app
from PIL import Image, ImageOps
from werkzeug.utils import secure_filename

Image.MAX_IMAGE_PIXELS = 25_000_000  # protects against decompression bombs
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


class UploadError(Exception):
    pass


def upload_dir():
    return os.path.join(current_app.config["UPLOAD_FOLDER"], "donations")


def save_donation_image(file_storage):
    """Returns (stored_filename, original_filename) or None if no file was sent."""
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return None

    original = secure_filename(file_storage.filename)
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if ext not in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
        raise UploadError("Only JPG, PNG or WEBP images are allowed.")

    try:
        stream = file_storage.stream
        stream.seek(0)
        Image.open(stream).verify()          # is it really an image?
        stream.seek(0)
        img = Image.open(stream)
        fmt = img.format
        if fmt not in FORMATS:
            raise UploadError("Only JPG, PNG or WEBP images are allowed.")
        img = ImageOps.exif_transpose(img)   # fix rotation
        img.thumbnail((1280, 1280))
        if fmt == "JPEG":
            img = img.convert("RGB")
        os.makedirs(upload_dir(), exist_ok=True)
        stored = f"{uuid.uuid4().hex}.{FORMATS[fmt]}"
        img.save(os.path.join(upload_dir(), stored), format=fmt)  # re-encoded, no EXIF
    except UploadError:
        raise
    except Exception:
        raise UploadError("The file is not a valid image.")
    return stored, original[:255]