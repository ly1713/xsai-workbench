"""Seed an asset whose cover URL targets loopback."""

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import ContentItem, MediaAsset, PlatformAccount, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        account = PlatformAccount(platform="douyin", display_name="SSRF 验收", status="active")
        db.add(account)
        db.flush()
        content = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="ssrf-cover",
            title="私有封面验收",
            cover_url="http://127.0.0.1/private-cover.jpg",
        )
        db.add(content)
        db.flush()
        asset = MediaAsset(content_id=content.id, relative_path="douyin/ssrf")
        db.add(asset)
        db.commit()
        print({"asset_id": asset.id})
    finally:
        db.close()


if __name__ == "__main__":
    main()
