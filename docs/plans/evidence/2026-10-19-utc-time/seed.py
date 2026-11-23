"""Seed account/subscription timestamps known to be naive UTC."""

import json
from datetime import datetime

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import PlatformAccount, Subscription, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        account = db.query(PlatformAccount).order_by(PlatformAccount.id).first()
        if account is None:
            account = PlatformAccount(
                platform="douyin",
                display_name="时间验收账号",
                external_id="time-accept",
                credential_kind="cookie",
                status="active",
            )
            db.add(account)
            db.flush()
        # 2026-10-19 04:30 UTC must render as 12:30 in Asia/Shanghai.
        account.last_checked_at = datetime(2026, 10, 19, 4, 30, 0)
        if db.query(Subscription).count() == 0:
            db.add(
                Subscription(
                    account_id=account.id,
                    platform="douyin",
                    source_type="creator",
                    remote_id="time-creator",
                    title="时间验收博主",
                    last_sync_at=datetime(2026, 10, 19, 4, 30, 0),
                )
            )
        db.commit()
        print(json.dumps({"account_id": account.id}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
