"""Seed an isolated SQLite database for the total-header browser check."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import (
    ContentItem,
    MediaAsset,
    ModelCallAttempt,
    PlatformAccount,
    StorageRoot,
    SystemSetting,
)


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = db.query(StorageRoot).order_by(StorageRoot.id).first()
        if root is None:
            root = StorageRoot(name="header-wiring", path="/tmp/xsai-header-wiring-data", is_default=True)
            db.add(root)
            db.flush()
        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin",
                display_name="总数验收账号",
                external_id="header-wiring",
                credential_kind="cookie",
                status="active",
            )
            db.add(account)
            db.flush()
        for index in range(70):
            content = ContentItem(
                account_id=account.id,
                platform="douyin",
                external_id=f"header-wiring-{index:03d}",
                content_type="video",
                title=f"总数验收素材 {index:03d}",
                author_name="总数验收作者",
                author_id="header-wiring-author",
                published_at=datetime(2026, 10, 1, 12, index % 60),
            )
            db.add(content)
            db.flush()
            db.add(
                MediaAsset(
                    content_id=content.id,
                    storage_root_id=root.id,
                    relative_path=f"douyin/header-wiring/{index:03d}",
                    download_status="done",
                )
            )
        now = datetime(2026, 10, 21, 12, 0, 0)
        for index in range(3):
            db.add(
                ModelCallAttempt(
                    attempt_group_id=f"header-wiring-{index}",
                    work_type="text_analysis",
                    operation="analyze",
                    role="primary",
                    provider_name="验收供应商",
                    model_key="验收模型",
                    status="ok",
                    duration_ms=100 + index,
                    created_at=now + timedelta(seconds=index),
                )
            )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
