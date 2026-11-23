"""Run the real API with only the external model-provider HTTP call stubbed."""

import uvicorn

from app.modules import model_protocols


async def _fake_send_request(request, *, timeout):
    assert request.url == "https://provider.accept/v1/models", request.url
    assert request.method == "GET"
    assert request.headers.get("Authorization") == "Bearer sk-accept-secret"
    return {"data": [{"id": "model-a"}, {"id": "model-b"}]}


model_protocols.send_request = _fake_send_request

from app.main import app  # noqa: E402  patch before the API module imports the function


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(__import__("os").environ["PLATFORM_PORT"]))
