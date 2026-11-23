"""Seed a representative workbench dataset for the responsive layout check."""

import json
import tempfile
from datetime import datetime
from pathlib import Path

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import (
    ContentItem,
    ContentMetricSnapshot,
    CrawlTask,
    JobQueue,
    MediaAsset,
    PlatformAccount,
    StorageRoot,
    Subscription,
    SystemSetting,
)


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))

        root_path = Path(tempfile.gettempdir()) / "xsai-responsive-accept-storage"
        root_path.mkdir(parents=True, exist_ok=True)
        root = db.query(StorageRoot).order_by(StorageRoot.id).first()
        if root is None:
            root = StorageRoot(name="验收存储", path=str(root_path), is_default=True)
            db.add(root)
            db.flush()

        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin",
                display_name="验收账号：这是一个比较长的账号显示名称",
                external_id="accept-responsive",
                credential_kind="cookie",
                status="active",
            )
            db.add(account)
            db.flush()

        sub = db.query(Subscription).order_by(Subscription.id).first()
        if sub is None:
            sub = Subscription(
                account_id=account.id,
                platform="douyin",
                source_type="creator",
                remote_id="accept-creator",
                title="验收博主：长标题用于检查窄屏换行与按钮不重叠",
                enabled=True,
                sync_videos=True,
            )
            db.add(sub)
            db.flush()

        crawler = db.query(CrawlTask).order_by(CrawlTask.id).first()
        if crawler is None:
            db.add(
                CrawlTask(
                    platform="douyin",
                    account_id=account.id,
                    keyword="窄屏验收关键词",
                    limit_per_run=20,
                    comment_mode="off",
                )
            )

        for index in range(1, 4):
            external_id = f"responsive-accept-{index}"
            content = (
                db.query(ContentItem)
                .filter(ContentItem.platform == "douyin", ContentItem.external_id == external_id)
                .one_or_none()
            )
            if content is None:
                content = ContentItem(
                    account_id=account.id,
                    platform="douyin",
                    external_id=external_id,
                    content_type="video",
                    title=f"窄屏响应式验收素材 {index}：这是一条用于检查换行的较长标题",
                    author_name="验收作者",
                    author_id="accept-author",
                    url=f"https://example.invalid/video/{index}",
                    duration_sec=48 + index,
                    published_at=datetime(2026, 10, 18, 12, index, 0),
                )
                db.add(content)
                db.flush()
                db.add(ContentMetricSnapshot(content_id=content.id, play=12000 * index, like=900, comment=80))
            asset = (
                db.query(MediaAsset)
                .filter(MediaAsset.content_id == content.id)
                .one_or_none()
            )
            if asset is None:
                asset = MediaAsset(
                    content_id=content.id,
                    storage_root_id=root.id,
                    relative_path=f"douyin/accept/responsive-{index}",
                    video_file="video.mp4",
                    download_status="done",
                )
                db.add(asset)
                db.flush()

        if db.query(JobQueue).count() == 0:
            db.add(
                JobQueue(
                    job_type="download",
                    payload={"asset_id": 1},
                    status="error",
                    attempts=3,
                    max_attempts=3,
                    error="验收：上游 503，等待处理",
                )
            )
        db.commit()
        print(json.dumps({"account_id": account.id, "asset_count": db.query(MediaAsset).count()}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
