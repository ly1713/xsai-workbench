"""Backdate the probe row/job as if the client had already waited 7+ minutes."""

from datetime import datetime, timedelta

from app.db import SessionLocal
from app.models import AiModel, JobQueue


def main() -> None:
    db = SessionLocal()
    try:
        old = datetime.utcnow() - timedelta(minutes=8)
        for model in db.query(AiModel).all():
            if model.probe_status == "testing":
                model.probe_started_at = old
        for job in db.query(JobQueue).filter(JobQueue.job_type == "probe_model").all():
            if job.status in ("queued", "running"):
                job.created_at = old
                job.updated_at = old
                job.run_after = old
                job.heartbeat_at = None
                job.locked_at = old if job.status == "running" else None
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
