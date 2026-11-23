"""Seed one downloaded video, then register the breakdown DAG without a transcript."""

import json
from datetime import datetime

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import ContentItem, ContentMetricSnapshot, MediaAsset, PlatformAccount, StorageRoot, SystemSetting
from app.services.workflow_engine import register_workflow


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = db.query(StorageRoot).order_by(StorageRoot.id).first()
        if root is None:
            root = StorageRoot(name="accept", path="/tmp/xsai-workflow-accept", is_default=True)
            db.add(root)
            db.flush()
        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin",
                display_name="验收账号",
                external_id="accept-workflow",
                credential_kind="cookie",
                status="active",
            )
            db.add(account)
            db.flush()
        content = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="workflow-accept-1",
            content_type="video",
            title="工作流依赖验收：先转录，再理解，最后拆解",
            author_name="验收作者",
            author_id="accept-author",
            url="https://example.invalid/video/1",
            duration_sec=48,
            published_at=datetime(2026, 10, 18, 12, 0, 0),
        )
        db.add(content)
        db.flush()
        db.add(ContentMetricSnapshot(content_id=content.id, play=12000, like=900, comment=80))
        asset = MediaAsset(
            content_id=content.id,
            storage_root_id=root.id,
            relative_path="douyin/accept/workflow-accept-1",
            video_file="video.mp4",
            download_status="done",
        )
        db.add(asset)
        db.flush()
        register_workflow(
            db,
            asset.id,
            ["breakdown"],
            options={"force": False},
            commit=False,
        )
        db.commit()
        print(json.dumps({"asset_id": asset.id, "content_id": content.id}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
