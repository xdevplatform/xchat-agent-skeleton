from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

from xchat_bot.config import Settings
from xchat_bot.handler import GrokPassthrough, Message
from xchat_bot.store import Store


def _settings() -> Settings:
    return Settings(
        access_token="t",
        bot_user_id="1",
        pin="",
        signing_key_version="1",
        fingerprint="",
        private_keys_b64="",
        xai_api_key="k",
        xai_model="grok-4.3",
        imagine_model="grok-imagine-image-2.0",
        system_prompt="You are a test bot.",
        history_limit=10,
        poll_interval=4,
        db_path=Path("/tmp/unused.sqlite"),
        peer_user_ids=(),
        bearer_token="",
    )


class FakeGrok:
    def __init__(self) -> None:
        self.chats: list[list[dict]] = []
        self.imagines: list[tuple[str, bytes | None]] = []

    def chat(self, messages, *, temperature: float = 0.7) -> str:
        self.chats.append(messages)
        return "hello from grok"

    def imagine(self, prompt: str, reference: bytes | None = None) -> bytes:
        self.imagines.append((prompt, reference))
        return b"fake-image"


class HandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "t.sqlite")
        self.grok = FakeGrok()
        self.handler = GrokPassthrough(self.grok, self.store, _settings())

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_text_passthrough(self) -> None:
        reply = self.handler.handle(Message("9", "1-9", "hi"))
        self.assertEqual(reply.text, "hello from grok")
        self.assertIsNone(reply.image)
        self.assertEqual(self.store.history("9", 10)[-1]["content"], "hello from grok")
        self.assertEqual(self.grok.chats[0][0]["role"], "system")
        self.assertEqual(self.grok.chats[0][-1]["content"], "hi")

    def test_imagine_command(self) -> None:
        reply = self.handler.handle(Message("9", "1-9", "/imagine a fox"))
        self.assertEqual(reply.text, "Here's what I imagined.")
        self.assertEqual(reply.image, b"fake-image")
        self.assertEqual(self.grok.imagines, [("a fox", None)])

    def test_imagine_with_reference(self) -> None:
        photo = b"\x89PNG\r\n\x1a\nref"
        reply = self.handler.handle(Message("9", "1-9", "/imagine sketch this", (photo,)))
        self.assertEqual(self.grok.imagines, [("sketch this", photo)])
        self.assertEqual(reply.image, b"fake-image")

    def test_reset_clears_history(self) -> None:
        self.handler.handle(Message("9", "1-9", "remember this"))
        self.assertTrue(self.store.history("9", 10))
        reply = self.handler.handle(Message("9", "1-9", "/reset"))
        self.assertEqual(reply.text, "Starting fresh.")
        self.assertEqual(self.store.history("9", 10), [])

    def test_vision_parts_when_image_attached(self) -> None:
        photo = b"\xff\xd8fakejpeg"
        self.handler.handle(Message("9", "1-9", "what is this?", (photo,)))
        content = self.grok.chats[0][-1]["content"]
        self.assertIsInstance(content, list)
        self.assertEqual(content[0]["type"], "image_url")
        self.assertTrue(content[0]["image_url"]["url"].startswith("data:image/jpeg"))
        self.assertEqual(content[-1]["text"], "what is this?")

    def test_grok_error_is_soft(self) -> None:
        self.grok.chat = MagicMock(side_effect=RuntimeError("down"))
        with self.assertLogs("xchat_bot.handler", level="ERROR"):
            reply = self.handler.handle(Message("9", "1-9", "hi"))
        self.assertIn("glitched", reply.text)


if __name__ == "__main__":
    unittest.main()
