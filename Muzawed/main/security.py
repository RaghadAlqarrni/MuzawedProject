"""Shared security helpers: upload validation, private document storage,
request throttling and security headers."""

import hashlib
import os
import uuid

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from PIL import Image, UnidentifiedImageError

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


# ---------- storage ----------

class PrivateStorage(FileSystemStorage):
    """Storage outside MEDIA_ROOT. Files here are never served by a URL; they are
    streamed by a view that checks permissions first. The folder is read from
    settings on every access, so it follows PRIVATE_MEDIA_ROOT overrides."""

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None


def private_storage():
    return PrivateStorage()


@deconstructible
class RandomName:
    """upload_to callable that replaces the user's filename with a random one."""

    def __init__(self, folder: str):
        self.folder = folder

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1].lower()[:6]
        return f"{self.folder}/{uuid.uuid4().hex}{ext}"


# ---------- upload validation ----------

def validate_pdf(upload):
    """Accept only real PDFs up to 10 MB. Checking the first bytes stops an HTML
    or script file renamed to .pdf."""
    if upload.size > MAX_DOCUMENT_BYTES:
        raise ValidationError("حجم الملف أكبر من 10 ميجابايت.")
    if not upload.name.lower().endswith(".pdf"):
        raise ValidationError("يُقبل ملف PDF فقط.")
    position = upload.tell() if hasattr(upload, "tell") else 0
    upload.seek(0)
    header = upload.read(5)
    upload.seek(position)
    if header != b"%PDF-":
        raise ValidationError("الملف ليس PDF صالحًا.")


DOCUMENT_TYPES = {b"%PDF-": ".pdf", b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


def validate_document(upload):
    """Accept PDF, JPG or PNG files up to 10 MB, checked by their first bytes."""
    if upload.size > MAX_DOCUMENT_BYTES:
        raise ValidationError("حجم الملف أكبر من 10 ميجابايت.")
    upload.seek(0)
    header = upload.read(8)
    upload.seek(0)
    for magic, ext in DOCUMENT_TYPES.items():
        if header.startswith(magic):
            upload.name = f"{uuid.uuid4().hex}{ext}"
            return
    raise ValidationError("يُقبل ملف PDF أو صورة JPG/PNG فقط.")


def validate_image(upload):
    """Accept JPEG, PNG or WebP images up to 5 MB, verified by decoding them."""
    if upload.size > MAX_IMAGE_BYTES:
        raise ValidationError("حجم الصورة أكبر من 5 ميجابايت.")
    try:
        upload.seek(0)
        with Image.open(upload) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationError("يُقبل صورة JPG أو PNG أو WebP فقط.")
    finally:
        upload.seek(0)
    if image_format not in IMAGE_FORMATS:
        raise ValidationError("يُقبل صورة JPG أو PNG أو WebP فقط.")
    # Make the extension match the real format so it is served with the right type.
    upload.name = f"{uuid.uuid4().hex}{IMAGE_FORMATS[image_format]}"


# ---------- throttling ----------

def client_ip(request) -> str:
    """The client IP. X-Forwarded-For is trusted only for the number of proxies
    configured in TRUSTED_PROXY_COUNT, so it cannot be spoofed to dodge limits."""
    proxies = settings.TRUSTED_PROXY_COUNT
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if proxies and forwarded:
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        if len(hops) >= proxies:
            return hops[-proxies]
    return request.META.get("REMOTE_ADDR", "")


def _key(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]
    return f"throttle:{prefix}:{digest}"


def is_limited(prefix: str, *parts: str, limit: int) -> bool:
    return cache.get(_key(prefix, *parts), 0) >= limit


def hit(prefix: str, *parts: str, window: int) -> int:
    key = _key(prefix, *parts)
    if cache.add(key, 1, timeout=window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window)
        return 1


def reset(prefix: str, *parts: str):
    cache.delete(_key(prefix, *parts))


# ---------- headers ----------

class SecurityHeadersMiddleware:
    """Adds a Content-Security-Policy and Permissions-Policy to every response."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = "; ".join(f"{name} {value}" for name, value in settings.CONTENT_SECURITY_POLICY.items())

    def __call__(self, request):
        response = self.get_response(request)
        if self.csp:
            response.headers.setdefault("Content-Security-Policy", self.csp)
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response


CONTENT_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def private_file_response(field_file, download_name: str):
    """Stream a private file with a fixed, safe content type."""
    from django.http import FileResponse, Http404

    if not field_file or not field_file.storage.exists(field_file.name):
        raise Http404
    ext = os.path.splitext(field_file.name)[1].lower()
    content_type = CONTENT_TYPES.get(ext)
    if content_type is None:
        # Files from before validation existed: never render them in the browser.
        response = FileResponse(field_file.open("rb"), as_attachment=True, filename=download_name,
                                content_type="application/octet-stream")
    else:
        response = FileResponse(field_file.open("rb"), filename=download_name + ext, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def checked_image(request, field_name):
    """Return the uploaded image if it is a real JPG/PNG/WebP, otherwise None
    with an error message for the user. For views that save files without a form."""
    from django.contrib import messages

    upload = request.FILES.get(field_name)
    if not upload:
        return None
    try:
        validate_image(upload)
    except ValidationError as error:
        messages.error(request, error.messages[0], "alert-danger")
        return None
    return upload
