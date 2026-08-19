from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from xchat_bot.x_api import RateLimited, XChatClient, http_status, retry_after_seconds


class _Fake429(Exception):
    def __init__(self, retry_after: str = "30") -> None:
        self.response = type(
            "Resp",
            (),
            {"status_code": 429, "headers": {"Retry-After": retry_after}},
        )()


def _http_429(retry_after: str = "30") -> _Fake429:
    return _Fake429(retry_after)


class RateLimitHelpersTests(unittest.TestCase):
    def test_status_and_retry_after(self) -> None:
        err = _http_429("45")
        self.assertEqual(http_status(err), 429)
        self.assertEqual(retry_after_seconds(err), 45.0)


class GetEventsTests(unittest.TestCase):
    def test_429_does_not_retry_over_http(self) -> None:
        api = XChatClient("token")
        api.client = MagicMock()
        api.client.chat.get_conversation_events.side_effect = _http_429()
        api._request = MagicMock()
        with self.assertRaises(RateLimited) as caught:
            api.get_events("1-2")
        self.assertGreaterEqual(caught.exception.retry_after, 1)
        api._request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
