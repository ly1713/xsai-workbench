"""Seed an isolated acceptance database for capability/scheduling UI checks."""

from datetime import datetime

from app.core.crypto import encrypt_credential
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import AccountCredential, CrawlTask, PlatformAccount, StorageRoot, Subscription, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = StorageRoot(name="验收存储", path="/tmp/xsai-cfg-accept-storage", is_default=True)
        db.add(root)
        db.flush()
        douyin = PlatformAccount(
            platform="douyin", display_name="抖音验收号", external_id="dy-accept",
            credential_kind="cookie", status="active", storage_root_id=root.id,
        )
        xhs = PlatformAccount(
            platform="xhs", display_name="小红书验收号", external_id="xhs-accept",
            credential_kind="cookie", status="active", storage_root_id=root.id,
        )
        db.add_all([douyin, xhs])
        db.flush()
        for account in (douyin, xhs):
            db.add(AccountCredential(account_id=account.id, ciphertext=encrypt_credential({"cookie": "accept=1"})))
        db.add_all([
            Subscription(
                account_id=douyin.id, platform="douyin", source_type="favorite", remote_id="dy-fav",
                title="抖音收藏", enabled=True, interval_minutes=None,
                comment_mode="gate", auto_transcribe=None, auto_analyze=None,
            ),
            Subscription(
                account_id=xhs.id, platform="xhs", source_type="creator", remote_id="xhs-creator",
                title="小红书博主", enabled=True, sync_videos=True, interval_minutes=120,
                comment_mode="force", auto_transcribe=False, auto_analyze=True,
            ),
            CrawlTask(
                platform="douyin", keyword="露营", account_id=douyin.id, enabled=True,
                interval_minutes=60, comment_mode="force", to_candidate=True, limit_per_run=30,
            ),
        ])
        db.commit()
        print("seeded")
    finally:
        db.close()


if __name__ == "__main__":
    main()
