import base64
import logging

logger = logging.getLogger(__name__)


async def read_form_data(request):
    """Read form data including file uploads."""
    logger.warning("[DEBUG] form_reader.py - read_form_data called")

    form = await request.form()
    logger.warning(f"[DEBUG] Form keys: {list(form.keys())}")

    url = form.get("url") or ""
    framework = form.get("framework") or "selenium"

    screenshot_b64 = None
    screenshot_field = form.get("screenshot")

    logger.warning(f"[DEBUG] screenshot_field type: {type(screenshot_field).__name__}")
    logger.warning(f"[DEBUG] screenshot_field is None: {screenshot_field is None}")

    if screenshot_field is not None:
        logger.warning(f"[DEBUG] screenshot_field has 'read': {hasattr(screenshot_field, 'read')}")
        if hasattr(screenshot_field, "read"):
            content = await screenshot_field.read()
            logger.warning(f"[DEBUG] Read {len(content) if content else 0} bytes")
            if content:
                screenshot_b64 = base64.b64encode(content).decode("utf-8")
                logger.warning(f"[DEBUG] Encoded to base64, length: {len(screenshot_b64)}")

    result = {
        "url": url.strip() if url.strip() else None,
        "framework": framework,
        "screenshot_b64": screenshot_b64
    }

    logger.warning(f"[DEBUG] read_form_data result: url={result['url']}, framework={result['framework']}, has_b64={result['screenshot_b64'] is not None}")

    return result
