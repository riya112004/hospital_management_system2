import unittest

import consultation_summary
import stream_api


SUMMARY = {"symptoms": ["Fever for 2 days"], "medicines": []}


class Sender:
    def __init__(self, fail_on: str | None = None):
        self.messages = []
        self.fail_on = fail_on

    async def __call__(self, message):
        if message["type"] == self.fail_on:
            raise RuntimeError("client went away")
        self.messages.append(message)


class SendSummaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_summary_after_pending(self):
        send = Sender()
        await stream_api.send_summary(send, "मुझे fever है", summarise=lambda text: SUMMARY)
        self.assertEqual(
            send.messages,
            [{"type": "summary_pending"}, {"type": "summary", "summary": SUMMARY}],
        )

    async def test_summary_error_after_complete(self):
        def fail(text):
            raise consultation_summary.SummaryError("Ollama is not running")

        send = Sender()
        await stream_api.send_summary(send, "text", summarise=fail)
        self.assertEqual(
            send.messages,
            [
                {"type": "summary_pending"},
                {"type": "summary_error", "detail": "Ollama is not running"},
            ],
        )

    async def test_unexpected_error_has_generic_detail(self):
        def crash(text):
            raise ValueError("internal detail")

        send = Sender()
        with self.assertLogs("stream_api", level="ERROR"):
            await stream_api.send_summary(send, "text", summarise=crash)
        self.assertEqual(send.messages[-1]["type"], "summary_error")
        self.assertNotIn("internal detail", send.messages[-1]["detail"])

    async def test_no_summary_for_empty_text(self):
        send = Sender()
        await stream_api.send_summary(send, "  ", summarise=lambda text: SUMMARY)
        self.assertEqual(send.messages, [])

    async def test_disconnect_during_summary(self):
        send = Sender(fail_on="summary")
        await stream_api.send_summary(send, "text", summarise=lambda text: SUMMARY)
        self.assertEqual(send.messages, [{"type": "summary_pending"}])


if __name__ == "__main__":
    unittest.main()
