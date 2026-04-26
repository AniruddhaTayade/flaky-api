from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from app.models import GenerateResponse, Framework
from app.services.scraper import scrape_url
from app.services.screenshot import process_screenshot
from app.services.generator import generate_tests
from typing import Optional

router = APIRouter()


@router.post("/generate", response_model=GenerateResponse)
async def generate_endpoint(
    url: Optional[str] = Form(None),
    framework: str = Form("selenium"),
    screenshot: Optional[UploadFile] = File(None)
):
    if not url and not screenshot:
        raise HTTPException(
            status_code=400,
            detail="Must provide either a URL or screenshot"
        )

    page_context = ""
    screenshot_b64 = None
    target_url = url or "uploaded screenshot"

    if url:
        try:
            page_context = await scrape_url(url)
        except Exception as e:
            raise HTTPException(
                status_code=422,
                detail=f"Failed to scrape URL: {str(e)}"
            )

    if screenshot:
        try:
            screenshot_b64 = await process_screenshot(screenshot)
        except Exception as e:
            raise HTTPException(
                status_code=422,
                detail=f"Failed to process screenshot: {str(e)}"
            )

    try:
        fw = Framework(framework)
        result = await generate_tests(
            framework=fw,
            page_context=page_context,
            screenshot_b64=screenshot_b64,
            url=target_url
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Test generation failed: {str(e)}"
        )
