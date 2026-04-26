from pydantic import BaseModel
from typing import Optional
from enum import Enum


class Framework(str, Enum):
    selenium = "selenium"
    playwright = "playwright"


class GenerateRequest(BaseModel):
    url: Optional[str] = None
    framework: Framework = Framework.selenium
    screenshot_base64: Optional[str] = None


class TestFile(BaseModel):
    filename: str
    content: str
    language: str = "python"


class GenerateResponse(BaseModel):
    success: bool
    framework: str
    url: Optional[str] = None
    files: list[TestFile]
    summary: str
    test_count: int
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"
