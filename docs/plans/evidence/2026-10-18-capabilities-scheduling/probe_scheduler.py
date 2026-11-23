"""Run one isolated crawl-scan tick and report the resulting queue state."""

from __future__ import annotations

import asyncio
import json

from sqlalchemy import select

from app.core.scheduler import enqueue_due_crawl_tasks
from app.db import SessionLocal
from app.models import CrawlTask, JobQueue


async def main() -> None:
    await enqueue_due_crawl_tasks()
    db = SessionLocal()
    try:
        task = db.scalar(select(CrawlTask).where(CrawlTask.keyword == "露营"))
        assert task is not None
        jobs = db.scalars(select(JobQueue).where(JobQueue.job_type == "crawl")).all()
        print(json.dumps({
            "jobs": len(jobs),
            "task_id": task.id,
            "last_attempt_at": task.last_attempt_at.isoformat() if task.last_attempt_at else None,
        }))
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
