"""Seed a failed breakdown whose workflow step has not caught up yet."""

from __future__ import annotations

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import (
    ContentItem,
    MediaAsset,
    PipelineRun,
    PipelineStep,
    PlatformAccount,
    StorageRoot,
    SystemSetting,
    ViralBreakdown,
)


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        root = StorageRoot(name="验收存储", path="/tmp/xsai-breakdown-accept-storage", is_default=True)
        db.add(root)
        db.flush()
        account = PlatformAccount(
            platform="douyin",
            display_name="验收账号",
            external_id="accept-breakdown",
            status="active",
            storage_root_id=root.id,
        )
        db.add(account)
        db.flush()
        content = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id="accept-breakdown-video",
            content_type="video",
            title="拆解失败状态验收素材",
            author_name="验收作者",
            duration_sec=18,
        )
        db.add(content)
        db.flush()
        asset = MediaAsset(
            content_id=content.id,
            storage_root_id=root.id,
            relative_path="douyin/accept-breakdown-video",
            download_status="done",
            transcribe_status="done",
            analyze_status="done",
            understand_status="done",
            process_tier="advanced",
        )
        db.add(asset)
        db.flush()
        run = PipelineRun(asset_id=asset.id, status="error", error="拆解失败")
        db.add(run)
        db.flush()
        db.add_all([
            PipelineStep(run_id=run.id, step="transcribe", status="done"),
            PipelineStep(run_id=run.id, step="understand_video", status="done"),
            PipelineStep(
                run_id=run.id,
                step="breakdown",
                status="waiting_prerequisite",
                depends_on=["transcribe", "understand_video"],
            ),
        ])
        db.add(ViralBreakdown(
            asset_id=asset.id,
            status="error",
            error="模型配置失效：拆解没有可用模型",
        ))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
