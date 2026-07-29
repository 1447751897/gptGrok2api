from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from services import email_assistant_service as eas


class EmailAssistantServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file_path = Path(self.tmp.name) / "email_assistant.json"
        self.patcher = mock.patch.object(eas, "EMAIL_ASSISTANT_FILE", self.file_path)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_import_list_and_public_fields(self) -> None:
        text = "\n".join(
            [
                "one@outlook.com----pw1----client-a----refresh-a",
                "two@outlook.com----pw2----client-b----refresh-b",
                "one@outlook.com----pw1----client-a----refresh-a",
            ]
        )
        result = eas.import_mailboxes(text)
        self.assertEqual(result["imported"], 2)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["total"], 2)
        listed = eas.list_mailboxes()
        self.assertEqual(listed["total"], 2)
        first = listed["mailboxes"][0]
        self.assertIn("client_id_mask", first)
        self.assertNotIn("refresh_token", first)
        self.assertNotIn("password", first)

    def test_extract_code_and_links(self) -> None:
        message = {
            "subject": "Verify your email",
            "text_content": "Your verification code is 654321. Visit https://accounts.x.ai/sign-up/verify?token=abc",
            "html_content": '<a href="https://example.com/confirm-account">Confirm</a>',
        }
        public = eas._public_message(message)
        self.assertEqual(public["code"], "654321")
        self.assertTrue(public["links"])
        self.assertTrue(any(item["likely_verify"] for item in public["links"]))
        self.assertTrue(public["verify_links"])

    def test_update_and_delete(self) -> None:
        eas.import_mailboxes("demo@outlook.com----pw----cid----rtoken")
        mailbox_id = eas.list_mailboxes()["mailboxes"][0]["id"]
        updated = eas.update_mailbox(mailbox_id, label="工作邮箱", note="测试")
        self.assertEqual(updated["label"], "工作邮箱")
        self.assertEqual(updated["note"], "测试")
        deleted = eas.delete_mailbox(mailbox_id)
        self.assertEqual(deleted["total"], 0)


if __name__ == "__main__":
    unittest.main()
