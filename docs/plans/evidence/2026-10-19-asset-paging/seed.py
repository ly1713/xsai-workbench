"""Seed enough assets to exercise a second page and a route filter."""

import json
import tempfile
from datetime import datetime
from pathlib import Path

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import ContentItem, MediaAsset, PlatformAccount, StorageRoot, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root_path = Path(tempfile.gettempdir()) / "xsai-paging-accept-storage"
        root_path.mkdir(parents=True, exist_ok=True)
        root = db.query(StorageRoot).order_by(StorageRoot.id).first()
        if root is None:
            root = StorageRoot(name="分页验收", path=str(root_path), is_default=True)
            db.add(root)
            db.flush()
        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin",
                display_name="分页验收账号",
                external_id="paging-accept",
                credential_kind="cookie",
                status="active",
            )
            db.add(account)
            db.flush()

        for index in range(70):
            external_id = f"paging-{index:03d}"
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
                    title=f"分页验收素材 {index:03d}",
                    author_name="分页作者",
                    author_id="paging-author",
                    published_at=datetime(2026, 10, 1, 12, index % 60),
                )
                db.add(content)
                db.flush()
            if db.query(MediaAsset).filter(MediaAsset.content_id == content.id).first() is None:
                db.add(
                    MediaAsset(
                        content_id=content.id,
                        storage_root_id=root.id,
                        relative_path=f"douyin/paging/{index:03d}",
                        download_status="done",
                    )
                )
        db.commit()
        print(json.dumps({"asset_count": db.query(MediaAsset).count()}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
