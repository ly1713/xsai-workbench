"""Seed deterministic data for the adversarial security acceptance run."""

from __future__ import annotations

from pathlib import Path

from app.core import media_cache
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import ContentItem, CreatorProfile, MediaAsset, PlatformAccount, StorageRoot, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = StorageRoot(name="security-accept", path="/tmp/xsai-security-accept-storage", is_default=True)
        db.add(root)
        db.flush()
        account = PlatformAccount(
            platform="wechat_mp",
            display_name="验收账号",
            external_id="security-accept",
            credential_kind="cookie",
            status="active",
        )
        db.add(account)
        db.flush()
        profile = CreatorProfile(
            platform="wechat_mp",
            author_id="accept-author",
            author_name="验收作者",
            avatar="https://example.invalid/avatar.png",
        )
        db.add(profile)
        db.flush()
        content = ContentItem(
            account_id=account.id,
            platform="wechat_mp",
            external_id="security-article",
            content_type="article",
            title="文章图片安全验收",
            author_name="验收作者",
            author_id=profile.author_id,
            url="https://example.invalid/article",
            extra={
                "html": (
                    '<p>正文第一段</p>'
                    '<img src="http://127.0.0.1:9222/json/version">'
                    '<img src="https://example.invalid/safe.jpg">'
                )
            },
        )
        db.add(content)
        db.flush()
        asset = MediaAsset(
            content_id=content.id,
            storage_root_id=root.id,
            relative_path="wechat_mp/security-article",
            download_status="done",
        )
        db.add(asset)
        db.commit()

        # A deterministic cache entry proves the proxy route without external
        # network access.  The API still performs the signature and SSRF gate.
        media_cache.write(
            "article",
            asset.id,
            1,
            "https://example.invalid/safe.jpg",
            content_type="image/png",
            body=Path("/www/wwwroot/xsai-workbench/platform-api/web/public/favicon-32.png").read_bytes(),
        )
        media_cache.write(
            "avatar",
            profile.id,
            profile.avatar,
            content_type="image/png",
            body=Path("/www/wwwroot/xsai-workbench/platform-api/web/public/favicon-32.png").read_bytes(),
        )
        print({"asset_id": asset.id, "profile_id": profile.id})
    finally:
        db.close()


if __name__ == "__main__":
    main()
