"""把 dev 库里已验证可用的模型接进临时验收库（用临时库自己的加密密钥重新加密）。

为什么要复制而不是直接连 dev 库：验收必须在**独立库**上做，否则会把 dev 的
真实数据搅进验收结论。模型凭证本身是本机资源，复制一份即可。
"""

import sys
from datetime import datetime

from app.core.crypto import decrypt_credential, encrypt_credential
from app.db import SessionLocal
from app.models import AiModel, AiProvider, ModelAssignment

SOURCE = {
    "provider": {
        "name": "NexAI 网关",
        "preset_key": "nexai",
        "protocol": "openai",
        "base_url": "http://192.0.2.11:4180/v1",
        "credential_source": "api_key",
        "config_revision": 1,
        "enabled": True,
        "last_test_status": "",
    },
    "model": {
        "model_key": "deepseek-v4.1-flash-free",
        "display_name": "deepseek-v4.1-flash-free",
        "import_source": "manual",
        "enabled": True,
        "probe_status": "partial",
        "capabilities": {
            "text": {"value": True, "source": "probe"},
            "json": {"value": True, "source": "probe"},
        },
    },
}


def main(plain_key: str) -> int:
    db = SessionLocal()
    try:
        provider = AiProvider(
            **SOURCE["provider"], api_key_encrypted=encrypt_credential({"api_key": plain_key})
        )
        db.add(provider)
        db.flush()
        model = AiModel(provider_id=provider.id, **SOURCE["model"])
        db.add(model)
        db.flush()
        db.add(
            ModelAssignment(
                work_type="text_analysis", primary_model_id=model.id, auto_configured=False
            )
        )
        db.commit()
        print(f"provider={provider.id} model={model.id} assigned text_analysis")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
