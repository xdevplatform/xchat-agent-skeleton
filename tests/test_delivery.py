from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from xchat_bot.bot import activity_to_page
from xchat_bot.chat import event_attachments, event_key_version, message_text
from xchat_bot.store import Store
from xchat_bot.x_api import _merge_pages, _pages


class ActivityPageTests(unittest.TestCase):
    def test_maps_stream_payload(self) -> None:
        page = activity_to_page(
            {
                "conversation_id": "1:2",
                "sender_id": "1",
                "encoded_event": "abc",
                "id": "evt1",
                "created_at_msec": 1_700_000_000_000,
                "conversation_key_change_event": "keyblob",
            }
        )
        assert page is not None
        self.assertEqual(page["data"][0]["id"], "evt1")
        self.assertEqual(page["data"][0]["conversation_id"], "1-2")
        self.assertEqual(page["meta"]["conversation_key_events"], ["keyblob"])

    def test_ignores_join_without_ciphertext(self) -> None:
        self.assertIsNone(activity_to_page({"conversation_id": "1-2", "sender_id": "1"}))


class ChatHelpersTests(unittest.TestCase):
    def test_message_text_and_attachments(self) -> None:
        event = {
            "type": "Message",
            "key_version": "99",
            "content": {
                "text": "hello",
                "attachments": [{"media_hash_key": "abc", "attachment_type": "media"}],
            },
        }
        self.assertEqual(message_text(event), "hello")
        self.assertEqual(event_key_version(event), "99")
        self.assertEqual(event_attachments(event)[0]["media_hash_key"], "abc")

    def test_ignores_non_messages(self) -> None:
        self.assertEqual(message_text({"type": "KeyChange"}), "")


class PagesTests(unittest.TestCase):
    def test_consumes_generator_pages(self) -> None:
        def gen():
            yield {"data": [{"id": "1"}], "meta": {"next_token": "n"}}
            yield {"data": [{"id": "2"}], "meta": {}}

        merged = _merge_pages(_pages(gen()))
        ids = [row["id"] for row in merged["data"]]
        self.assertEqual(ids, ["1", "2"])

    def test_preserves_message_request_flag(self) -> None:
        merged = _merge_pages(
            [{"data": [], "meta": {"has_message_requests": True, "result_count": 0}}]
        )
        self.assertTrue(merged["meta"]["has_message_requests"])
        self.assertEqual(merged["meta"]["result_count"], 0)

    def test_stops_after_max_pages(self) -> None:
        def gen():
            yield {"data": [{"id": "1"}]}
            yield {"data": [{"id": "2"}]}

        pages = _pages(gen(), max_pages=1)
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0]["data"][0]["id"], "1")


class StoreTests(unittest.TestCase):
    def test_seen_watch_and_history(self) -> None:
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "t.sqlite")
            try:
                self.assertFalse(store.seen("1-2", "e1"))
                store.mark_seen("1-2", "e1")
                self.assertTrue(store.seen("1-2", "e1"))
                store.watch_conversation("1:2", "9")
                self.assertEqual(store.watched_ids(), ["1-2"])
                self.assertEqual(store.peer_ids(), ["9"])
                store.append("9", "user", "hi")
                store.append("9", "assistant", "hello")
                self.assertEqual(
                    store.history("9", 10),
                    [
                        {"role": "user", "content": "hi"},
                        {"role": "assistant", "content": "hello"},
                    ],
                )
                store.clear_history("9")
                self.assertEqual(store.history("9", 10), [])
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
