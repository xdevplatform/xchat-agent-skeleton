"""Grok chat and Grok Imagine clients. Swap prompts/models here, not the X Chat loop."""

from __future__ import annotations

import base64
import json
from typing import Any
from urllib.request import Request, urlopen

from xchat_bot.config import Settings

CHAT_URL = "https://api.x.ai/v1/chat/completions"
IMAGES_URL = "https://api.x.ai/v1/images/generations"
EDITS_URL = "https://api.x.ai/v1/images/edits"


def _data_uri(image: bytes) -> str:
    kind = "png" if image[:8] == b"\x89PNG\r\n\x1a\n" else "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(image).decode('ascii')}"


class Grok:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _post(self, url: str, body: dict[str, Any], timeout: int) -> dict[str, Any]:
        req = Request(
            url,
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.settings.xai_api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.7,
    ) -> str:
        payload = self._post(
            CHAT_URL,
            {
                "model": self.settings.xai_model,
                "temperature": temperature,
                "messages": messages,
            },
            timeout=60,
        )
        return str(payload["choices"][0]["message"]["content"]).strip()

    def imagine(self, prompt: str, reference: bytes | None = None) -> bytes:
        if reference:
            return self._decode_image(
                self._post(
                    EDITS_URL,
                    {
                        "model": self.settings.imagine_model,
                        "prompt": prompt,
                        "image": {"url": _data_uri(reference), "type": "image_url"},
                        "n": 1,
                        "response_format": "b64_json",
                    },
                    timeout=120,
                )
            )
        return self._decode_image(
            self._post(
                IMAGES_URL,
                {
                    "model": self.settings.imagine_model,
                    "prompt": prompt,
                    "n": 1,
                    "response_format": "b64_json",
                    "aspect_ratio": "1:1",
                    "resolution": "1k",
                    "quality": "medium",
                },
                timeout=120,
            )
        )

    @staticmethod
    def _decode_image(payload: dict[str, Any]) -> bytes:
        rows = payload.get("data") or []
        if not rows:
            raise RuntimeError(f"Imagine returned no images: {payload!r}"[:300])
        row = rows[0] if isinstance(rows[0], dict) else {}
        b64 = row.get("b64_json")
        if b64:
            return base64.b64decode(b64)
        url = row.get("url")
        if not url:
            raise RuntimeError("Imagine response missing b64_json and url")
        with urlopen(url, timeout=60) as img:
            return img.read()
