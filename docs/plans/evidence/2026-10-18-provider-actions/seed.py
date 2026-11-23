"""Seed an isolated provider for the model-access action acceptance."""

from app.core.crypto import encrypt_credential
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import AiProvider, SystemSetting


def main() -> None:
    db = SessionLocal()
    try:
        db.merge(SystemSetting(key="admin_password_hash", value=hash_password("accept1234")))
        db.add(AiProvider(
            name="验收供应商",
            preset_key="custom",
            protocol="openai",
            base_url="https://provider.accept/v1",
            api_key_encrypted=encrypt_credential({"api_key": "sk-accept-secret"}),
            enabled=True,
            config_revision=1,
        ))
        db.commit()
        print("seeded")
    finally:
        db.close()


if __name__ == "__main__":
    main()
