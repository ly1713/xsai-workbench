"""Seed an isolated instance with a legacy LLM config for single-route acceptance."""

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        db.merge(SystemSetting(key="llm_base_url", value="https://legacy.example/v1"))
        db.merge(SystemSetting(key="llm_api_key", value="sk-accept-legacy"))
        db.merge(SystemSetting(key="llm_model", value="legacy-model"))
        db.merge(SystemSetting(key="process_classify_model", value="legacy-classify"))
        db.merge(SystemSetting(key="process_vision_model", value="legacy-vision"))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
