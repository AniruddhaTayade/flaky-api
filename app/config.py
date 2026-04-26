from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    OPENROUTER_API_KEY: str
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    PRIMARY_MODEL: str = "qwen/qwen3-coder-480b-a35b-instruct:free"
    FALLBACK_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "https://flaky-ui.vercel.app"
    ]
    MAX_SCRAPE_TIMEOUT: int = 30
    MAX_CONTENT_LENGTH: int = 100000

    class Config:
        env_file = ".env"


settings = Settings()
