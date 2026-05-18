import uuid
import ssl
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine
from app.database import Job
from app.config import settings


def get_sync_engine(url: str):
    if not url:
        raise ValueError("DATABASE_URL is not set")

    clean_url = url.split('?')[0]
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    return create_engine(
        clean_url,
        connect_args={"sslcontext": ssl_context}
    )


_sync_session_factory = None


def _get_session_factory():
    global _sync_session_factory
    if _sync_session_factory is None:
        engine = get_sync_engine(settings.DATABASE_URL)
        _sync_session_factory = sessionmaker(bind=engine)
    return _sync_session_factory


def create_job(url: str, framework: str) -> str:
    job_id = str(uuid.uuid4())
    with _get_session_factory()() as session:
        job = Job(
            id=job_id,
            url=url,
            framework=framework,
            status="pending",
            current_step=0
        )
        session.add(job)
        session.commit()
    return job_id


def update_job_sync(job_id: str, status: str, step: int,
                    result: str = None, error: str = None):
    with _get_session_factory()() as session:
        job = session.query(Job).filter(Job.id == job_id).first()
        if job:
            job.status = status
            job.current_step = step
            if result:
                job.result = result
            if error:
                job.error = error
            session.commit()


async def get_job(job_id: str, db) -> Job:
    from sqlalchemy import select
    result = await db.execute(select(Job).where(Job.id == job_id))
    return result.scalar_one_or_none()
