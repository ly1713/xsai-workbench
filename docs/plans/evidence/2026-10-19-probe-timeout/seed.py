"""Seed a model whose probe is stuck in testing with no live job."""

import json
from datetime import datetime, timedelta

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import AiModel, AiProvider, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        provider = AiProvider(
            name="验收供应商",
            preset_key="custom",
            protocol="openai",
            base_url="https://example.invalid",
            enabled=True,
        )
        db.add(provider)
        db.flush()
        model = AiModel(
            provider_id=provider.id,
            model_key="stuck-model",
            display_name="卡住的检测模型",
            enabled=True,
            probe_status="untested",
            probe_started_at=datetime.utcnow() - timedelta(hours=2),
        )
        db.add(model)
        db.commit()
        print(json.dumps({"model_id": model.id}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
