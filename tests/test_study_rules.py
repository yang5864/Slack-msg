import unittest
from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import send_slack
from study_rules import apply_day


class StudyRulesTests(unittest.TestCase):
    def test_escalation_rewards_carryover_and_retry(self):
        state = {"last_date": None, "members": {}, "result": None}
        amounts = {"멤버": 15_000}
        member = {"멤버"}

        def close(day, *, photo=False, token=False, study=False):
            return apply_day(
                state, amounts, day, member, member if photo else set(),
                member if token else set(), member if study else set(),
            )

        self.assertEqual(close(date(2026, 12, 14))[0]["charged"], {"멤버": 1000})
        self.assertEqual(close(date(2026, 12, 15))[0]["charged"], {"멤버": 1500})
        close(date(2026, 12, 16), photo=True, study=True)
        entry = state["members"]["멤버"]
        self.assertEqual(entry["next_fine"], 1500)
        close(date(2026, 12, 17), photo=True, study=True)
        self.assertEqual(entry["base_sessions"], 0)
        for day in range(18, 23):
            result, _ = close(date(2026, 12, day), photo=True, study=True)
        self.assertEqual(result["rewards"], ["멤버"])
        self.assertFalse(close(date(2026, 12, 22), photo=True, study=True)[1])
        self.assertEqual(entry["tokens"], 2)
        self.assertEqual(close(date(2027, 1, 4), token=True)[0]["approved"], ["멤버"])
        self.assertEqual(entry["tokens"], 2)
        close(date(2027, 1, 5), token=True)
        close(date(2027, 1, 6), token=True)
        result, _ = close(date(2027, 1, 7), token=True)
        self.assertEqual(result["denied"], ["멤버"])
        self.assertEqual(amounts["멤버"], 18_500)

    @patch("send_slack.post_message")
    @patch("send_slack.channel_history")
    def test_announcement_can_resume_after_morning_post(self, history, post):
        now = datetime(2026, 12, 11, 9, 10, tzinfo=ZoneInfo("Asia/Seoul"))
        morning = send_slack.build_morning_message(now.date())
        history.return_value = [{"text": morning}]
        send_slack.send_morning_message(now)
        post.assert_called_once_with(send_slack.RULES_ANNOUNCEMENT)
        history.return_value.append({"text": send_slack.RULES_ANNOUNCEMENT})
        post.reset_mock()
        send_slack.send_morning_message(now)
        post.assert_not_called()
