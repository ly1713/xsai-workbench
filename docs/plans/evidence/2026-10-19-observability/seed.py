"""Seed one failed job with structured logs and a committed worker event."""

import json

from app.core.events import publish
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import JobQueue, SystemSetting
from app.services import alerts
from app.services.foundation import log_task


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        job = JobQueue(
            job_type="download",
            payload={"asset_id": 4242},
            status="error",
            attempts=3,
            max_attempts=3,
            error="验收：上游 503，连续重试后失败",
        )
        db.add(job)
        db.flush()
        log_task(db, job.id, "download", "info", "领取任务 download", actor="worker")
        log_task(
            db,
            job.id,
            "download",
            "error",
            "任务失败: upstream unavailable (503)",
            detail={"error": "upstream unavailable (503)", "code": "download_failed"},
            actor="worker",
        )
        alert = alerts.raise_job_failure(db, job, message="上游 503，连续重试后失败")
        event_id = publish(
            "asset_status",
            {"asset_id": 4242, "download": "error", "job_id": job.id},
            db=db,
        )
        db.commit()
        print(json.dumps({"job_id": job.id, "event_id": event_id, "alert_id": alert.id}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
