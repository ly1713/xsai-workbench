"""Seed content so the overview chart has a real series."""

import json
from datetime import datetime, timedelta

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import ContentItem, ContentMetricSnapshot, PlatformAccount, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin", display_name="图表验收", external_id="chart-accept", status="active"
            )
            db.add(account)
            db.flush()
        now = datetime(2026, 10, 19, 12, 0, 0)
        for index in range(14):
            external_id = f"chart-{index}"
            if db.query(ContentItem).filter(ContentItem.external_id == external_id).first():
                continue
            content = ContentItem(
                account_id=account.id,
                platform="douyin" if index % 2 else "bilibili",
                external_id=external_id,
                content_type="video",
                title=f"图表数据 {index}",
                published_at=now - timedelta(days=index),
                created_at=now - timedelta(days=index),
            )
            db.add(content)
            db.flush()
            db.add(ContentMetricSnapshot(content_id=content.id, play=1000 * (index + 1), like=100))
        db.commit()
        print(json.dumps({"ok": True}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
