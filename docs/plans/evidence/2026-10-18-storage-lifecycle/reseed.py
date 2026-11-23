"""Restore the acceptance asset after a previous browser run soft-deleted it."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AnalysisResult, ContentItem, DeletionAudit, MediaAsset, StorageRoot, Transcript


BASE = Path("/tmp/xsai-storage-accept-1sff4f")


def main() -> None:
    db = SessionLocal()
    root = db.scalar(select(StorageRoot).where(StorageRoot.name == "验收临时根"))
    content = db.scalar(select(ContentItem).where(ContentItem.external_id == "ui-storage-1"))
    assert root is not None and content is not None
    relative = "douyin/acceptance/creator/2026-10-18/ui-asset"
    target = BASE / "storage" / relative
    target.mkdir(parents=True, exist_ok=True)
    (target / "demo.mp4").write_bytes(b"\x00" * 4096)
    asset = db.scalar(select(MediaAsset).where(MediaAsset.content_id == content.id))
    if asset is None:
        asset = MediaAsset(
            content_id=content.id,
            storage_root_id=root.id,
            relative_path=relative,
            video_file="demo.mp4",
            download_status="done",
            transcribe_status="done",
            process_tier="basic",
        )
        db.add(asset)
        db.flush()
    else:
        asset.deleted_at = None
        asset.relative_path = relative
        asset.video_file = "demo.mp4"
    if db.scalar(select(Transcript).where(Transcript.asset_id == asset.id)) is None:
        db.add(Transcript(asset_id=asset.id, language="zh", model="base", segments=[], full_text="验收转录文本"))
    if db.scalar(select(AnalysisResult).where(AnalysisResult.asset_id == asset.id)) is None:
        db.add(AnalysisResult(asset_id=asset.id, summary="验收摘要", tags=["验收"], model="mock"))
    for audit in db.scalars(select(DeletionAudit).where(DeletionAudit.asset_id == asset.id)).all():
        audit.status = "completed"
        audit.finished_at = __import__("datetime").datetime.utcnow()
    db.commit()
    print("reseeded", asset.id)
    db.close()


if __name__ == "__main__":
    main()
