"""验收取证脚本：在临时库里造一条可拆解的素材（内容 + 转录 + 视频理解 + 指标 + 评论）。

写的是和线上采集/转录/理解 worker 完全相同的表和字段。之后的
dispatch → claim → packet → submit 全流程都走真实 HTTP，不 mock 任何一层。
"""

import sys
from datetime import datetime, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import (
    Comment,
    ContentItem,
    ContentMetricSnapshot,
    MediaAsset,
    PlatformAccount,
    Transcript,
    VideoUnderstanding,
)


def main(external_id: str) -> int:
    db = SessionLocal()
    try:
        account = db.scalar(
            select(PlatformAccount).where(PlatformAccount.platform == "douyin")
        )
        if account is None:
            account = PlatformAccount(
                platform="douyin", display_name="验收账号", status="active",
                external_id="accept-user-1",
            )
            db.add(account)
            db.flush()

        content = ContentItem(
            account_id=account.id,
            platform="douyin",
            external_id=external_id,
            content_type="video",
            title="验收：3 秒钩子实测",
            author_name="验收作者",
            author_id="acc-a",
            url=f"https://www.douyin.com/video/{external_id}",
            duration_sec=42,
            published_at=datetime.utcnow() - timedelta(days=1),
        )
        db.add(content)
        db.flush()

        # 同作者的其它作品：料包里「播放 / 中位数倍数」需要同账号样本才可信。
        for i in range(3):
            other = ContentItem(
                account_id=account.id,
                platform="douyin",
                external_id=f"{external_id}-peer{i}",
                content_type="video",
                title=f"同期作品 {i}",
                author_name="验收作者",
                author_id="acc-a",
                url="https://www.douyin.com/video/x",
                duration_sec=30,
                published_at=datetime.utcnow() - timedelta(days=2 + i),
            )
            db.add(other)
            db.flush()
            db.add(
                ContentMetricSnapshot(
                    content_id=other.id, play=500 + i * 100, like=30, comment=4,
                    favorite=2, share=1, captured_at=datetime.utcnow(),
                )
            )

        asset = MediaAsset(
            content_id=content.id,
            relative_path=f"douyin/{content.id}",
            video_file="v.mp4",
            download_status="done",
            transcribe_status="done",
            analyze_status="done",
            understand_status="done",
            process_tier="advanced",
        )
        db.add(asset)
        db.flush()

        db.add(
            Transcript(
                asset_id=asset.id,
                language="zh",
                model="accept-whisper",
                segments=[
                    {"start": 0, "end": 3, "text": "你有没有想过，最贵的那瓶不一定最好"},
                    {"start": 3, "end": 12, "text": "我拿三瓶不同价位的做了盲测，结果第三瓶赢了"},
                    {"start": 12, "end": 28, "text": "差别在配料表的第二行，不是品牌"},
                    {"start": 28, "end": 42, "text": "记住这一条，下次别再为包装付钱"},
                ],
                full_text=(
                    "[0:00-0:03] 你有没有想过，最贵的那瓶不一定最好\n"
                    "[0:03-0:12] 我拿三瓶不同价位的做了盲测，结果第三瓶赢了\n"
                    "[0:12-0:28] 差别在配料表的第二行，不是品牌\n"
                    "[0:28-0:42] 记住这一条，下次别再为包装付钱"
                ),
            )
        )
        db.add(
            VideoUnderstanding(
                asset_id=asset.id,
                category="other",
                summary="手持近景盲测，三次揭晓时画面切黑再亮",
                dimensions={"visual": "近景瓶身 + 揭晓黑屏", "audio": "口播为主"},
                timeline=[
                    {"t": 0, "event": "反常识提问"},
                    {"t": 30, "event": "揭晓"},
                    {"t": 40, "event": "行动建议"},
                ],
                signals={"hook_visible_text": "最贵的≠最好"},
                moments=[{"start": 0, "end": 3, "reason": "反常识开场"}],
                evidence_class="words",
                understanding_confidence=0.82,
                model="accept-vlm",
                status="done",
            )
        )
        db.add(
            ContentMetricSnapshot(
                content_id=content.id, play=12000, like=880, comment=96,
                favorite=210, share=64, captured_at=datetime.utcnow(),
            )
        )
        for cid, text, likes in (
            ("c1", "求链接", 42),
            ("c2", "第二行到底看什么", 31),
            ("c3", "我也盲测过，真不一样", 18),
        ):
            db.add(
                Comment(
                    content_id=content.id, platform="douyin", comment_id=cid,
                    nickname="观众", content=text, like_count=likes,
                )
            )
        db.commit()
        print(asset.id)
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1] if len(sys.argv) > 1 else "accept-mcp-1") else 1)
