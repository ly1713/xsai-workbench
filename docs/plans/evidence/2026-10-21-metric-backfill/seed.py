"""Seed known, unknown, and snapshot-less video rows for backfill acceptance."""

from __future__ import annotations

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import (
    ContentItem,
    ContentMetricSnapshot,
    MediaAsset,
    PlatformAccount,
    SystemSetting,
)


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        account = PlatformAccount(
            platform="douyin",
            display_name="指标验收账号",
            external_id="metric-accept",
            credential_kind="cookie",
            status="active",
        )
        db.add(account)
        db.flush()
        known = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="known-play",
            content_type="video",
            title="已知播放的素材",
        )
        unknown = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="unknown-play",
            content_type="video",
            title="播放未知的素材",
        )
        no_snapshot = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="no-snapshot-play",
            content_type="video",
            title="完全没有指标快照的素材",
        )
        article = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="article-without-play",
            content_type="article",
            title="没有播放指标的文章",
        )
        db.add_all([known, unknown, no_snapshot, article])
        db.flush()
        db.add_all(
            [
                MediaAsset(content_id=known.id, download_status="done"),
                MediaAsset(content_id=unknown.id, download_status="done"),
                MediaAsset(content_id=no_snapshot.id, download_status="done"),
                MediaAsset(content_id=article.id, download_status="done"),
                ContentMetricSnapshot(content_id=known.id, play=1234, like=12),
                ContentMetricSnapshot(content_id=unknown.id, play=None, like=7),
            ]
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
