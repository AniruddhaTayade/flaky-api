from fastapi import UploadFile
from PIL import Image
import io
import base64

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'gif'}
ALLOWED_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/gif'}
MAX_WIDTH = 1920
MAX_HEIGHT = 1080


async def process_screenshot(file: UploadFile) -> str:
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Invalid image type: {file.content_type}. Allowed: {', '.join(ALLOWED_MIME_TYPES)}")

    if file.filename:
        ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        if ext and ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Invalid file extension: {ext}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}")

    contents = await file.read()

    if not contents:
        raise ValueError("Empty file uploaded")

    try:
        image = Image.open(io.BytesIO(contents))
    except Exception as e:
        raise ValueError(f"Cannot open image: {str(e)}")

    if image.format and image.format.lower() not in ['jpeg', 'png', 'webp', 'gif']:
        raise ValueError(f"Invalid image format: {image.format}")

    width, height = image.size
    if width > MAX_WIDTH or height > MAX_HEIGHT:
        ratio = min(MAX_WIDTH / width, MAX_HEIGHT / height)
        new_width = int(width * ratio)
        new_height = int(height * ratio)
        image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)

    if image.mode in ('RGBA', 'P'):
        rgb_image = Image.new('RGB', image.size, (255, 255, 255))
        if image.mode == 'P':
            image = image.convert('RGBA')
        rgb_image.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
        image = rgb_image

    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=85, optimize=True)
    buffer.seek(0)

    base64_string = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return base64_string
