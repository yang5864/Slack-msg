from datetime import datetime
from zoneinfo import ZoneInfo

from config import FULL_EXEMPT_DATES, NEW_RULES_START_DATE, RULES_ANNOUNCEMENT_DATE, SERVICE_END_DATE, STUDY_START_DATE
from slack_utils import channel_history, is_test_message, post_message


KST = ZoneInfo("Asia/Seoul")
RULES_ANNOUNCEMENT_TITLE = "[12월 14일부터] 알고리즘 스터디 운영 규칙 변경"
RULES_ANNOUNCEMENT = (
    f"📢 *{RULES_ANNOUNCEMENT_TITLE}*\n\n"
    "• 12월 10일 회식 정산분을 반영했습니다.\n"
    "• 매월 면제권 1장을 지급합니다. 인증 스레드에 `면제권 사용`이라고 적으면 1장이 차감되며, "
    "남은 면제권은 소멸 없이 이월됩니다.\n"
    "• 면접·특별 사유는 공가로 신청할 수 있습니다. 인증 스레드에 사진을 첨부해 주세요. "
    "공가 인정 여부는 운영진이 확인하며, 인정된 공가는 횟수 제한이 없습니다. "
    "봇은 사진 첨부를 일반 인증으로 처리합니다.\n"
    "• 다음 미제출 벌금은 1,000원부터 시작합니다. 미제출 때마다 현재 금액이 부과되고, "
    "다음 벌금은 500원씩 올라갑니다. (1,000원 → 1,500원 → 2,000원)\n"
    "• 아침 스터디 참여자는 인증 사진을 첨부한 같은 댓글에 `스터디 참여`라고 적어 주세요. "
    "다음 벌금이 500원 내려가며 최저 금액은 1,000원입니다. "
    "이미 1,000원인 상태에서 참여한 날을 5회 모으면 면제권 1장을 추가 지급합니다."
)


def build_morning_message(today):
    today_str = today.strftime("%m월 %d일")
    exempt_reason = FULL_EXEMPT_DATES.get(today)

    if exempt_reason:
        return (
            f"📋 *[{today_str}] 오늘의 인증!*\n"
            f"오늘은 *전원 면제일*입니다 — {exempt_reason}\n"
            "제출 의무는 없으며, 원하시는 분은 자유롭게 인증해 주세요. 😊"
        )

    if today >= NEW_RULES_START_DATE:
        return (
            f"🔥 *[{today_str}] 오늘의 인증!*\n"
            "이 스레드에 오늘 푼 문제의 인증 사진을 올려 주세요.\n"
            "아침 스터디에 참여했다면 사진을 첨부한 같은 댓글에 `스터디 참여`라고 적어 주세요.\n"
            "면제권을 쓰려면 `면제권 사용`이라고 적어 주세요. 공가는 관련 사진을 첨부해 주세요."
        )

    return (
        f"🔥 *[{today_str}] 오늘의 인증!*\n"
        "이 스레드에 오늘 푼 알고리즘 문제의 인증 이미지를 올려 주세요!\n\n"
        "💡 면제권은 횟수 제한 없이 사용할 수 있습니다. "
        "사용 시 `면제권 사용`이라고 댓글을 남기거나, "
        "면제 사유 관련 이미지를 대신 올리면 자동 면제 처리됩니다."
    )


def send_morning_message(now=None):
    now = now or datetime.now(KST)
    today = now.date()

    if today < STUDY_START_DATE:
        print(f"2기 시작일({STUDY_START_DATE}) 전이므로 아침 알림을 보내지 않습니다.")
        return
    if SERVICE_END_DATE and today >= SERVICE_END_DATE:
        print(f"2기 종료일({SERVICE_END_DATE}) 이후이므로 아침 알림을 보내지 않습니다.")
        return

    if today == RULES_ANNOUNCEMENT_DATE:
        start = datetime.combine(today, datetime.min.time(), tzinfo=KST)
        texts = [message.get("text", "") for message in channel_history(str(start.timestamp()))
                 if not is_test_message(message)]
        morning_title = f"[{today:%m월 %d일}] 오늘의 인증!"
        if not any(morning_title in text for text in texts):
            post_message(build_morning_message(today))
        if not any(RULES_ANNOUNCEMENT_TITLE in text for text in texts):
            post_message(RULES_ANNOUNCEMENT)
    else:
        post_message(build_morning_message(today))
    print("2기 아침 인증글 전송 완료!")


if __name__ == "__main__":
    send_morning_message()
