"""Seed one usable text model with only text_analysis assigned."""

from __future__ import annotations

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import AiModel, AiProvider, ModelAssignment, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        provider = AiProvider(
            name="验收供应商",
            preset_key="custom",
            protocol="openai",
            base_url="https://api.example.invalid/v1",
            credential_source="api_key",
            api_key_encrypted="not-used-by-read-only-acceptance",
            config_revision=1,
            enabled=True,
        )
        db.add(provider)
        db.flush()
        model = AiModel(
            provider_id=provider.id,
            model_key="accept-text-only",
            display_name="验收文字模型",
            enabled=True,
            capabilities={
                "text": {"value": True, "source": "probe", "config_revision": 1},
                "json": {"value": True, "source": "probe", "config_revision": 1},
                "image": {"value": False, "source": "probe", "config_revision": 1},
                "video": {"value": False, "source": "probe", "config_revision": 1},
            },
            probe_status="partial",
        )
        db.add(model)
        db.flush()
        db.add(
            ModelAssignment(
                work_type="text_analysis",
                primary_model_id=model.id,
                fallback_model_id=None,
                auto_configured=False,
            )
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
