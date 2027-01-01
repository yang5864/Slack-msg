import base64
import json
import sys
import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import check_slack
import midnight_report
import miss_tracker
import send_slack
import test_notifications
from config import (
    FIXED_FINE_AMOUNT,
    FULL_EXEMPT_DATES,
    MEMBERS,
    PENDING_MEMBERS,
    SLACK_CHANNEL_ID,
    STUDY_START_DATE,
    active_members,
)


KST = ZoneInfo("Asia/Seoul")


class StudyBotTests(unittest.TestCase):
    def test_second_season_configuration(self):
        self.assertEqual(SLACK_CHANNEL_ID, "C0C562P5YK0")
        self.assertEqual(STUDY_START_DATE, date(2026, 10, 1))
        self.assertEqual(FIXED_FINE_AMOUNT, 1_000)
        self.assertEqual(len(MEMBERS), 9)
        self.assertEqual(PENDING_MEMBERS, ())
        self.assertEqual(MEMBERS["U0C6VD4LY3S"], "김수현")
        self.assertEqual(MEMBERS["U0C5SPBRHKQ"], "홍상우")
        self.assertEqual(len(active_members(date(2026, 10, 1))), 9)
        self.assertEqual(len(active_members(date(2026, 10, 2))), 9)

    def test_departed_member_is_excluded_from_checks_but_keeps_fine(self):
        user_id = "U0C6VD4LY3S"
        self.assertIn(user_id, active_members(date(2026, 12, 14)))
        self.assertNotIn(user_id, active_members(date(2026, 12, 15)))
        self.assertNotIn(user_id, active_members(date(2026, 12, 16)))
        self.assertEqual(len(active_members(date(2026, 12, 16))), 8)
        summary = check_slack.build_cumulative_fine_summary({"김수현": 18_000}, {})
        self.assertIn(f"<@{user_id}> (김수현): *18,000원*", summary)

    def test_morning_message_describes_unlimited_exemptions(self):
        message = send_slack.build_morning_message(date(2026, 10, 1))
        self.assertIn("10월 01일", message)
        self.assertIn("횟수 제한 없이", message)
        self.assertIn("`면제권 사용`", message)
        self.assertIn("면제 사유 관련 이미지", message)
        self.assertNotIn("면제권 사용(사유:", message)

    def test_weekday_holidays_are_exempt(self):
        self.assertEqual({d: label for d, label in FULL_EXEMPT_DATES.items() if d.year == 2026}, {
            date(2026, 10, 5): "개천절 대체공휴일",
            date(2026, 10, 9): "한글날",
            date(2026, 12, 25): "성탄절",
        })
        self.assertIn("전원 면제일", send_slack.build_morning_message(date(2026, 10, 5)))
        holidays = [d for d in FULL_EXEMPT_DATES if d.year == 2027]
        self.assertEqual(len(holidays), 15)
        for day in holidays:
            self.assertLess(day.weekday(), 5)
            self.assertIn("전원 면제일", send_slack.build_morning_message(day))

    @patch("check_slack.close_day", return_value=({}, {}, {}))
    @patch("check_slack.post_message")
    @patch("check_slack.thread_replies")
    @patch("check_slack.channel_history")
    def test_january_first_is_exempt_even_with_regular_morning_post(self, history, replies, post, close):
        target = date(2027, 1, 1)
        names = set(active_members(target).values())
        for messages in ([], [{"ts": "100.0", "text": "🔥 *[01월 01일] 오늘의 인증!*"}]):
            history.return_value = messages
            check_slack.check_and_notify(datetime(2027, 1, 2, 9, 9, tzinfo=KST))
            close.assert_called_once_with(target, names, names, set(), set())
            replies.assert_not_called()
            self.assertIn("[01월 01일 분량] 전원 면제일", post.call_args.args[0])
            self.assertIn("신정", post.call_args.args[0])
            close.reset_mock()

    @patch("check_slack.record_misses")
    @patch("check_slack.post_message")
    @patch("check_slack.thread_replies", return_value=[])
    @patch("check_slack.channel_history")
    def test_holiday_morning_post_does_not_suppress_final_notice(
        self, history, _replies, post_message, record_misses
    ):
        record_misses.return_value = {}
        history.return_value = [{
            "ts": "100.0",
            "text": send_slack.build_morning_message(date(2026, 10, 5)),
        }]

        check_slack.check_and_notify(datetime(2026, 10, 6, 9, 9, tzinfo=KST))

        message = post_message.call_args.args[0]
        self.assertIn("📋 *[10월 05일 분량] 전원 면제일*", message)
        self.assertIn("*전체 누적 벌금액: 0원*", message)
        record_misses.assert_called_once_with(date(2026, 10, 5), [])

    def test_exemption_request_needs_no_reason(self):
        self.assertTrue(check_slack.is_exemption_request("면제권 사용"))
        self.assertTrue(check_slack.is_exemption_request("면제권 사용(사유: 게임)"))
        self.assertTrue(check_slack.is_exemption_request("면제권 사용 어제 못했네"))
        self.assertTrue(check_slack.is_exemption_request("오늘은 면제권 사용 할게요"))
        self.assertFalse(check_slack.is_exemption_request("오늘은 못했네"))

    def test_cumulative_fines_are_ranked_descending_with_stable_ties(self):
        message = check_slack.build_cumulative_fine_summary({"홍상우": 3_000, "김수현": 2_000, "이지민": 2_000})
        lines = [line.strip() for line in message.splitlines() if "<@" in line]
        self.assertEqual(len(lines), 9)
        self.assertTrue(lines[0].startswith("1. <@U0C5SPBRHKQ>"))
        self.assertTrue(lines[1].startswith("2. <@U0C5FH37PL4>"))
        self.assertTrue(lines[2].startswith("3. <@U0C6VD4LY3S>"))
        self.assertTrue(lines[3].startswith("4. <@U0BGQCYEUD6>"))
        self.assertTrue(lines[-1].startswith("9. <@U0C5A3T04UA>"))
        self.assertIn("*전체 누적 벌금액: 7,000원*", message)

    @patch("check_slack.record_misses")
    @patch("check_slack.post_message")
    @patch("check_slack.thread_replies")
    @patch("check_slack.channel_history")
    def test_each_missing_member_is_charged_fixed_fine(self, history, replies, post_message, record_misses):
        member_ids = list(active_members(date(2026, 10, 1)))
        record_misses.return_value = {MEMBERS[user_id]: 2_000 for user_id in member_ids[:7]}
        record_misses.return_value["홍상우"] = 1_000
        history.return_value = [{"ts": "100.0", "text": "*[10월 01일] 오늘의 인증!*"}]
        replies.return_value = [
            {"ts": "100.0", "text": "parent"},
            {
                "ts": "101.0",
                "user": member_ids[0],
                "text": "병원 진료 확인서",
                "files": [{"mimetype": "image/png"}],
            },
            {
                "ts": "102.0",
                "user": member_ids[1],
                "text": "면제권 사용 어제 못했네",
                "files": [],
            },
            {
                "ts": "103.0",
                "user": "U0C6VD4LY3S",
                "files": [{"mimetype": "image/png"}],
            },
        ]

        check_slack.check_and_notify(datetime(2026, 10, 2, 9, 9, tzinfo=KST))

        message = post_message.call_args.args[0]
        self.assertIn("1인당 1,000원", message)
        self.assertIn(f"<@{member_ids[2]}> ({MEMBERS[member_ids[2]]}): 2회 · *2,000원*", message)
        self.assertNotIn("이번 발생액 합계", message)
        self.assertNotIn("마감 시간(오전 9시 9분)이 지났습니다.", message)
        self.assertIn("*전체 누적 벌금액: 15,000원*", message)
        self.assertIn("<@U0C6VD4LY3S> (김수현): 0회 · *0원*", message)
        self.assertIn("<@U0C5SPBRHKQ> (홍상우): 1회 · *1,000원*", message)
        self.assertNotIn("<@U0C6VD4LY3S> (김수현): 이번", message)
        self.assertIn("<@U0C5SPBRHKQ> (홍상우): 이번 *1,000원*", message)
        self.assertNotIn("지금 송금하지 않아도 됩니다", message)
        self.assertNotIn("카카오뱅크", message)
        self.assertIn("면제권 사용 (횟수 제한 없음)", message)
        self.assertIn(f"  • <@{member_ids[1]}>", message)
        self.assertNotIn(f"  • <@{member_ids[0]}>\n", message)
        record_misses.assert_called_once_with(date(2026, 10, 1), member_ids[2:7] + [member_ids[8]])

    @patch("check_slack.record_misses")
    @patch("check_slack.post_message")
    @patch("check_slack.thread_replies")
    @patch("check_slack.channel_history")
    def test_all_submitted_notice_includes_cumulative_amount(
        self, history, replies, post_message, record_misses
    ):
        member_ids = list(active_members(date(2026, 10, 1)))
        history.return_value = [{"ts": "100.0", "text": "*[10월 01일] 오늘의 인증!*"}]
        replies.return_value = [
            {"ts": "100.0", "text": "parent"},
            *[
                {"ts": str(101 + index), "user": user_id, "files": [{"mimetype": "image/png"}]}
                for index, user_id in enumerate(member_ids)
            ],
        ]
        record_misses.return_value = {MEMBERS[member_ids[0]]: 2_000, MEMBERS[member_ids[1]]: 1_000}

        check_slack.check_and_notify(datetime(2026, 10, 2, 9, 9, tzinfo=KST))

        message = post_message.call_args.args[0]
        self.assertIn("전원 제출 완료", message)
        self.assertIn(f"<@{member_ids[0]}> ({MEMBERS[member_ids[0]]}): 2회 · *2,000원*", message)
        self.assertIn(f"<@{member_ids[2]}> ({MEMBERS[member_ids[2]]}): 0회 · *0원*", message)
        self.assertIn("*전체 누적 벌금액: 3,000원*", message)
        record_misses.assert_called_once_with(date(2026, 10, 1), [])

    def test_amount_file_has_names_and_won_values(self):
        with open(miss_tracker.STATE_PATH, encoding="utf-8") as state_file:
            amounts = json.load(state_file)
        self.assertEqual(set(amounts), set(MEMBERS.values()))
        self.assertTrue(all(type(amount) is int and amount >= 0 and amount % 500 == 0
                            for amount in amounts.values()))

    @patch("miss_tracker._already_recorded", return_value=True)
    @patch("miss_tracker.load_amounts", return_value=({"홍상우": 1_000}, "existing-sha"))
    def test_repeat_check_does_not_increase_amount(self, _load_amounts, _already_recorded):
        self.assertEqual(
            miss_tracker.record_misses(date(2026, 10, 1), ["U0C5SPBRHKQ"]),
            {"홍상우": 1_000},
        )

    @patch("miss_tracker._github_context", return_value=("test-token", "owner/repo"))
    @patch("miss_tracker.load_amounts", return_value=({"홍상우": 1_000}, "existing-sha"))
    @patch("miss_tracker._already_recorded", return_value=False)
    def test_new_miss_adds_fixed_amount(self, _already_recorded, _load_amounts, _github_context):
        response = SimpleNamespace(raise_for_status=lambda: None)
        fake_requests = SimpleNamespace(put=unittest.mock.Mock(return_value=response))
        with patch.dict(sys.modules, {"requests": fake_requests}):
            amounts = miss_tracker.record_misses(date(2026, 10, 2), ["U0C5SPBRHKQ", "U0C6VD4LY3S"])

        self.assertEqual(amounts, {"홍상우": 2_000, "김수현": 1_000})
        payload = fake_requests.put.call_args.kwargs["json"]
        saved = json.loads(base64.b64decode(payload["content"]))
        self.assertEqual(saved, {"홍상우": 2_000, "김수현": 1_000})
        self.assertEqual(payload["sha"], "existing-sha")

    @patch("miss_tracker._github_context", return_value=("test-token", "owner/repo"))
    def test_commit_history_prevents_double_charge_and_detects_changed_result(self, _github_context):
        response = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: [{"commit": {"message": "Record study fines for 2026-10-02: 홍상우"}}],
        )
        fake_requests = SimpleNamespace(get=unittest.mock.Mock(return_value=response))
        with patch.dict(sys.modules, {"requests": fake_requests}):
            self.assertTrue(miss_tracker._already_recorded(date(2026, 10, 2), ["홍상우"]))
            with self.assertRaises(RuntimeError):
                miss_tracker._already_recorded(date(2026, 10, 2), ["김수현"])

    @patch("miss_tracker._github_context", return_value=("test-token", "owner/repo"))
    def test_migrated_legacy_record_is_not_charged_again(self, _github_context):
        response = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: [{"commit": {"message": "Record study misses for 2026-10-01"}}],
        )
        fake_requests = SimpleNamespace(get=unittest.mock.Mock(return_value=response))
        with patch.dict(sys.modules, {"requests": fake_requests}):
            self.assertTrue(miss_tracker._already_recorded(date(2026, 10, 1), ["홍상우"]))

    @patch("test_notifications.post_message")
    def test_three_test_messages_are_clearly_marked(self, post_message):
        test_notifications.send_test_notifications()

        self.assertEqual(post_message.call_count, 3)
        for call in post_message.call_args_list:
            message = call.args[0]
            self.assertIn("[2기 테스트]", message)
            self.assertNotIn("오늘의 인증!", message)
            self.assertNotIn("10월 01일", message)

    def test_disabled_midnight_report_skips_slack(self):
        with patch("midnight_report.MIDNIGHT_REPORT_ENABLED", False), \
             patch("midnight_report.channel_history") as history, \
             patch("midnight_report.post_message") as post:
            midnight_report.send_midnight_report(datetime(2026, 10, 2, 0, 0, tzinfo=KST))
        history.assert_not_called()
        post.assert_not_called()

    @patch("midnight_report.MIDNIGHT_REPORT_ENABLED", True)
    @patch("midnight_report.post_message")
    @patch("midnight_report.thread_replies")
    @patch("midnight_report.channel_history")
    def test_midnight_ignores_test_parent(self, history, replies, post_message):
        history.return_value = [
            {"ts": "100.0", "text": "[2기 테스트] *[10월 01일] 오늘의 인증!*"}
        ]

        midnight_report.send_midnight_report(datetime(2026, 10, 2, 0, 0, tzinfo=KST))

        replies.assert_not_called()
        post_message.assert_not_called()

    @patch("check_slack.post_message")
    @patch("check_slack.thread_replies")
    @patch("check_slack.channel_history")
    def test_check_ignores_test_parent(self, history, replies, post_message):
        history.return_value = [
            {"ts": "100.0", "text": "[2기 테스트] *[10월 01일] 오늘의 인증!*"}
        ]

        check_slack.check_and_notify(datetime(2026, 10, 2, 9, 9, tzinfo=KST))

        replies.assert_not_called()
        post_message.assert_not_called()


if __name__ == "__main__":
    unittest.main()
