from celery import Celery
from app.config import settings
import json
import ssl

celery_app = Celery(
    "flaky",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL
)

celery_app.conf.update(
    broker_use_ssl={
        'ssl_cert_reqs': ssl.CERT_NONE
    },
    redis_backend_use_ssl={
        'ssl_cert_reqs': ssl.CERT_NONE
    },
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)


def _get_redis_client():
    import redis
    url = settings.REDIS_URL
    if url.startswith("rediss://"):
        return redis.from_url(url, ssl_cert_reqs=ssl.CERT_NONE)
    return redis.from_url(url)


def update_job(job_id, status, step, result=None, error=None):
    try:
        r = _get_redis_client()
        key = f"flaky:job:{job_id}"
        existing = r.get(key)
        if existing:
            job_data = json.loads(existing)
        else:
            job_data = {"job_id": job_id}
        job_data["status"] = status
        job_data["current_step"] = step
        if result:
            job_data["result"] = result
        if error:
            job_data["error"] = error
        r.setex(key, 3600, json.dumps(job_data))
    except Exception:
        pass


@celery_app.task(bind=True, name="generate_tests")
def generate_tests_task(self, job_id: str, url: str,
                        framework: str, screenshot_b64: str = None):
    from app.services.scraper import _scrape_sync
    from app.services.generator import generate_tests_sync

    print(f"[DEBUG] generate_tests_task called: job_id={job_id}, url='{url}', framework={framework}")
    print(f"[DEBUG] Task args: screenshot_b64 length={len(screenshot_b64) if screenshot_b64 else 0}")

    # Fallback: try to read screenshot_b64 from Redis if not in task args
    if not screenshot_b64:
        try:
            r = _get_redis_client()
            if r:
                job_key = f"flaky:job:{job_id}"
                job_data_raw = r.get(job_key)
                if job_data_raw:
                    job_data = json.loads(job_data_raw)
                    screenshot_b64 = job_data.get("screenshot_b64")
                    if screenshot_b64:
                        print(f"[DEBUG] Retrieved screenshot_b64 from Redis, length={len(screenshot_b64)}")
        except Exception as e:
            print(f"[DEBUG] Failed to read screenshot_b64 from Redis: {e}")

    try:
        update_job(job_id, status="scraping", step=0)

        page_context = ""
        # If screenshot is provided, skip scraping entirely
        if screenshot_b64:
            print(f"[DEBUG] Screenshot provided (len={len(screenshot_b64)}), skipping scraper entirely")
        else:
            # Only scrape if url is a valid URL (starts with http)
            is_valid_url = url and url.strip().startswith(('http://', 'https://'))
            if is_valid_url:
                print(f"[DEBUG] Scraping URL: {url}")
                page_context = _scrape_sync(url)
            else:
                print(f"[DEBUG] No valid URL and no screenshot - page_context will be empty")

        update_job(job_id, status="analyzing", step=1)
        import time
        time.sleep(1)

        update_job(job_id, status="generating", step=2)

        from app.models import Framework
        fw = Framework(framework)
        result = generate_tests_sync(
            framework=fw,
            page_context=page_context,
            screenshot_b64=screenshot_b64,
            url=url or "uploaded screenshot"
        )

        update_job(job_id, status="executing", step=3)

        # Run tests in ACI (optional - fails gracefully)
        report_url = None
        try:
            from app.services.aci_runner import run_aci_tests
            print(f"[DEBUG] Starting ACI test runner...")
            report_url = run_aci_tests(job_id, result.files, framework)
            if report_url:
                print(f"[DEBUG] ACI test complete, report at: {report_url}")
            else:
                print(f"[DEBUG] ACI test did not produce a report")
        except Exception as e:
            print(f"[DEBUG] ACI runner failed (non-fatal): {e}")

        # Store result with report_url
        result_dict = result.dict()
        if report_url:
            result_dict["report_url"] = report_url

        result_json = json.dumps(result_dict)

        # Update job with report_url in Redis
        try:
            r = _get_redis_client()
            job_key = f"flaky:job:{job_id}"
            job_data_raw = r.get(job_key)
            if job_data_raw:
                job_data = json.loads(job_data_raw)
                job_data["report_url"] = report_url
                job_data["status"] = "complete"
                job_data["current_step"] = 4
                job_data["result"] = result_json
                r.setex(job_key, 3600, json.dumps(job_data))
            else:
                update_job(job_id, status="complete", step=4, result=result_json)
        except Exception:
            update_job(job_id, status="complete", step=4, result=result_json)

        return {"job_id": job_id, "status": "complete", "report_url": report_url}

    except Exception as e:
        update_job(
            job_id,
            status="failed",
            step=-1,
            error=str(e)
        )
        raise
