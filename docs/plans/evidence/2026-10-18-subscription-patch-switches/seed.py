"""Seed an isolated database for PATCH, account switches, and rescan acceptance."""

import os
from pathlib import Path

from app.core.crypto import encrypt_credential
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import (
    AccountCredential,
    ContentItem,
    PlatformAccount,
    StorageRoot,
    Subscription,
    SystemSetting,
)


def main() -> None:
    storage = Path(os.environ["ACCEPT_STORAGE"])
    storage.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = StorageRoot(name="验收专用根", path=str(storage), is_default=False)
        default = StorageRoot(name="默认根", path=str(storage / "default"), is_default=True)
        db.add_all([root, default])
        db.flush()
        account = PlatformAccount(
            platform="douyin",
            display_name="验收抖音号",
            external_id="accept-douyin",
            credential_kind="cookie",
            status="error",
            status_message="验收：需要重新扫码",
            storage_root_id=default.id,
        )
        bili = PlatformAccount(
            platform="bilibili",
            display_name="验收B站号",
            external_id="accept-bili",
            credential_kind="cookie",
            status="active",
            storage_root_id=default.id,
        )
        db.add_all([account, bili])
        db.flush()
        db.add_all([
            AccountCredential(account_id=account.id, ciphertext=encrypt_credential({"cookie": "a=1"})),
            AccountCredential(account_id=bili.id, ciphertext=encrypt_credential({"cookie": "b=1"})),
        ])
        sub = Subscription(
            account_id=account.id,
            platform="douyin",
            source_type="favorite",
            remote_id="favorite-1",
            title="验收收藏",
            enabled=True,
            storage_root_id=root.id,
            interval_minutes=45,
            auto_transcribe=False,
            auto_analyze=True,
            download_quality="1080",
            comment_mode="force",
            only_new=True,
        )
        db.add(sub)
        db.flush()
        db.add(ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="existing-item",
            title="已有素材",
            source_kind="subscription",
            source_id=sub.id,
        ))
        db.commit()
        print({"account_id": account.id, "bili_id": bili.id, "sub_id": sub.id, "root_id": root.id})
    finally:
        db.close()


if __name__ == "__main__":
    main()
