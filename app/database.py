from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import Column, String, Integer, DateTime, Text
from app.config import settings
import enum
import datetime
import uuid
import ssl

Base = declarative_base()


class JobStatus(str, enum.Enum):
    pending = "pending"
    scraping = "scraping"
    analyzing = "analyzing"
    generating = "generating"
    executing = "executing"
    complete = "complete"
    failed = "failed"


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    status = Column(String, default=JobStatus.pending)
    url = Column(String, nullable=True)
    framework = Column(String, default="selenium")
    current_step = Column(Integer, default=0)
    error = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow)


def create_engine_with_ssl(url: str):
    if not url:
        raise ValueError("DATABASE_URL is not set")

    clean_url = url.split('?')[0]

    if clean_url.startswith("postgresql://"):
        async_url = clean_url.replace(
            "postgresql://", "postgresql+asyncpg://", 1
        )
    else:
        async_url = clean_url

    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    return create_async_engine(
        async_url,
        connect_args={"ssl": ssl_context}
    )


engine = create_engine_with_ssl(settings.DATABASE_URL)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession,
                                 expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
