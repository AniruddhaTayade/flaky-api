from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    OPENROUTER_API_KEY: str
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    PRIMARY_MODEL: str = "qwen/qwen3-coder"
    FALLBACK_MODEL: str = "qwen/qwen3-coder:free"
    VISION_MODEL: str = "google/gemini-2.0-flash-001"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "https://flaky-ui.vercel.app"
    ]
    MAX_SCRAPE_TIMEOUT: int = 30
    MAX_CONTENT_LENGTH: int = 100000
    DATABASE_URL: str = ""
    REDIS_URL: str = ""

    # Azure settings
    AZURE_STORAGE_CONNECTION_STRING: str = ""
    AZURE_STORAGE_ACCOUNT: str = "flakystorage2000"
    AZURE_STORAGE_CONTAINER: str = "reports"
    AZURE_RESOURCE_GROUP: str = "flaky-rg"
    AZURE_SUBSCRIPTION_ID: str = ""
    AZURE_LOCATION: str = "eastus"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore"
    }


settings = Settings()
