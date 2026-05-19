import logging
logger = logging.getLogger(__name__)
logger.warning("[DEBUG] jobs.py module loaded - version 3")

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
import uuid
import asyncio
import json
import ssl

router = APIRouter()

jobs_store = {}


def _get_redis_client():
    import redis
    from app.config import settings
    url = settings.REDIS_URL
    if url and url.startswith("rediss://"):
        return redis.from_url(url, ssl_cert_reqs=ssl.CERT_NONE)
    elif url:
        return redis.from_url(url)
    return None


def _get_job_from_redis(job_id: str):
    try:
        r = _get_redis_client()
        if r:
            data = r.get(f"flaky:job:{job_id}")
            if data:
                return json.loads(data)
    except Exception:
        pass
    return jobs_store.get(job_id)


def _set_job_to_redis(job_id: str, job_data: dict):
    try:
        r = _get_redis_client()
        if r:
            r.setex(f"flaky:job:{job_id}", 3600, json.dumps(job_data))
            return True
    except Exception:
        pass
    jobs_store[job_id] = job_data
    return False


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict = {}

    async def connect(self, websocket: WebSocket, job_id: str):
        await websocket.accept()
        if job_id not in self.active_connections:
            self.active_connections[job_id] = []
        self.active_connections[job_id].append(websocket)

    def disconnect(self, websocket: WebSocket, job_id: str):
        if job_id in self.active_connections:
            try:
                self.active_connections[job_id].remove(websocket)
            except:
                pass

    async def send_status(self, job_id: str, data: dict):
        if job_id in self.active_connections:
            dead = []
            for ws in self.active_connections[job_id]:
                try:
                    await ws.send_json(data)
                except:
                    dead.append(ws)
            for ws in dead:
                try:
                    self.active_connections[job_id].remove(ws)
                except:
                    pass


manager = ConnectionManager()


@router.get("/jobs/health")
async def jobs_health():
    return {"status": "jobs router loaded"}


@router.post("/jobs")
async def create_job_endpoint(request: Request):
    try:
        from app.utils.form_reader import read_form_data

        logger.warning("[DEBUG] create_job_endpoint called - using form_reader")
        data = await read_form_data(request)

        url = data["url"]
        framework = data["framework"]
        screenshot_b64 = data["screenshot_b64"]
        target_url = url if url else "uploaded screenshot"

        job_id = str(uuid.uuid4())

        logger.warning(f"[DEBUG] Parsed: url='{target_url}', framework='{framework}', has_b64={screenshot_b64 is not None}, b64_len={len(screenshot_b64) if screenshot_b64 else 0}")

        job_data = {
            "job_id": job_id,
            "status": "pending",
            "current_step": 0,
            "url": target_url,
            "framework": framework,
            "screenshot_b64": screenshot_b64,
            "result": None,
            "error": None
        }
        _set_job_to_redis(job_id, job_data)

        from app.tasks import generate_tests_task
        logger.warning(f"[DEBUG] Calling task: job_id={job_id}, has_b64={screenshot_b64 is not None}")
        generate_tests_task.delay(
            job_id=job_id,
            url=target_url,
            framework=framework,
            screenshot_b64=screenshot_b64
        )

        return {"job_id": job_id, "status": "pending"}
    except Exception as e:
        import traceback
        logger.warning(f"[DEBUG] Exception: {e}")
        return {"error": str(e), "traceback": traceback.format_exc()}


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str):
    job = _get_job_from_redis(job_id)
    if not job:
        return {"job_id": job_id, "status": "pending", "current_step": 0}
    return job


@router.websocket("/ws/{job_id}")
async def websocket_endpoint(websocket: WebSocket, job_id: str):
    await manager.connect(websocket, job_id)
    try:
        last_status = None
        while True:
            job = _get_job_from_redis(job_id) or {
                "status": "pending",
                "current_step": 0
            }

            current_status = {
                "job_id": job_id,
                "status": job.get("status", "pending"),
                "current_step": job.get("current_step", 0),
                "error": job.get("error")
            }

            if current_status != last_status:
                if job.get("status") == "complete":
                    if job.get("result"):
                        current_status["result"] = job["result"]
                    if job.get("report_url"):
                        current_status["report_url"] = job["report_url"]
                await websocket.send_json(current_status)
                last_status = current_status.copy()

            if job.get("status") in ["complete", "failed"]:
                break

            await asyncio.sleep(1)

    except WebSocketDisconnect:
        manager.disconnect(websocket, job_id)
    except Exception as e:
        manager.disconnect(websocket, job_id)
