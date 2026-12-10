from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import (
    FIXED_FINE_AMOUNT,
    FULL_EXEMPT_DATES,
    MEMBERS,
    NEW_RULES_START_DATE,
    SERVICE_END_DATE,
    STUDY_START_DATE,
    active_members,
)
from miss_tracker import record_misses
from slack_utils import channel_history, has_image, is_test_message, post_message, thread_replies
from study_rules import close_day


KST = ZoneInfo("Asia/Seoul")


def is_exemption_request(text: str):
    """댓글에 '면제권 사용'이 포함되면 사유 검사 없이 인정한다."""
    return "면제권 사용" in (text or "")


def format_submit_time(timestamp: float, target_date) -> str:
    submitted_at = datetime.fromtimestamp(timestamp, tz=KST)
    day_label = "어제" if submitted_at.date() == target_date else "오늘"
    ampm = "오전" if submitted_at.hour < 12 else "오후"
    hour = submitted_at.hour % 12 or 12
    minute = f" {submitted_at.minute}분" if submitted_at.minute else ""
    return f"{day_label} {ampm} {hour}시{minute}"


def build_exemption_summary(approved, limited=False):
    if not approved:
        return ""
    lines = [f"  • <@{user_id}>" for user_id in approved]
    title = "면제권 사용" if limited else "면제권 사용 (횟수 제한 없음)"
    return f"\n\n🎟️ *{title}*\n" + "\n".join(lines)


def build_cumulative_fine_summary(fine_amounts, rules_state=None):
    ranked_members = sorted(MEMBERS.items(), key=lambda item: fine_amounts.get(item[1], 0), reverse=True)
    lines = []
    for rank, (user_id, name) in enumerate(ranked_members, start=1):
        amount = fine_amounts.get(name, 0)
        line = f"  {rank}. <@{user_id}> ({name}): "
        if rules_state is None:
            line += f"{amount // FIXED_FINE_AMOUNT}회 · *{amount:,}원*"
        else:
            member = rules_state.get(name, {})
            next_fine = member.get("next_fine", FIXED_FINE_AMOUNT)
            line += f"*{amount:,}원* · 다음 벌금 {next_fine:,}원 · 면제권 {member.get('tokens', 0)}장"
        lines.append(line)
    total = sum(fine_amounts.values())
    return (
        "\n\n📒 *누적 벌금 현황*\n"
        + "\n".join(lines)
        + f"\n*전체 누적 벌금액: {total:,}원*"
    )


def check_and_notify(now=None):
    now = now or datetime.now(KST)
    target = (now - timedelta(days=1)).date()
    target_str = target.strftime("%m월 %d일")

    if target < STUDY_START_DATE:
        print(f"2기 시작일({STUDY_START_DATE}) 전 분량이므로 검사를 생략합니다.")
        return
    if SERVICE_END_DATE and target >= SERVICE_END_DATE:
        print(f"2기 종료일({SERVICE_END_DATE}) 이후 분량이므로 검사를 생략합니다.")
        return

    members = active_members(target)

    target_9am = datetime.combine(target, datetime.min.time(), tzinfo=KST).replace(hour=9)
    messages = [
        message for message in channel_history(str(target_9am.timestamp()))
        if not is_test_message(message)
    ]

    if any(
        f"[{target_str} 분량]" in message.get("text", "")
        and any(
            marker in message.get("text", "")
            for marker in ("인증 마감", "전원 제출 완료", "마감 완료", "전원 면제일")
        )
        for message in messages
    ):
        print(f"{target_str} 마감 결과가 이미 전송되어 중복 실행을 생략합니다.")
        return

    parent = next(
        (
            message for message in messages
            if target_str in message.get("text", "") and "오늘의 인증!" in message.get("text", "")
        ),
        None,
    )
    if not parent:
        print(f"{target_str} 인증글을 찾지 못했습니다.")
        return

    new_rules = target >= NEW_RULES_START_DATE
    cutoff = datetime.combine(now.date(), datetime.min.time(), tzinfo=KST).replace(hour=9, minute=9)
    submitted_at = {}
    token_requests = set()
    study_participants = set()
    for reply in thread_replies(parent["ts"]):
        if reply.get("ts") == parent["ts"]:
            continue
        user_id = reply.get("user")
        if user_id not in members:
            continue

        reply_ts = float(reply["ts"])
        if new_rules and reply_ts >= cutoff.timestamp():
            continue
        if has_image(reply):
            submitted_at[user_id] = min(reply_ts, submitted_at.get(user_id, reply_ts))
            if "스터디 참여" in (reply.get("text") or ""):
                study_participants.add(user_id)

        if is_exemption_request(reply.get("text", "")):
            token_requests.add(user_id)

    if target in FULL_EXEMPT_DATES:
        rules_state = None
        if new_rules:
            names = set(members.values())
            _, fine_amounts, rules_state = close_day(target, names, names, set(), set())
        else:
            fine_amounts = record_misses(target, [])
        post_message(
            f"📋 *[{target_str} 분량] 전원 면제일*\n"
            f"{FULL_EXEMPT_DATES[target]} — 벌금 없이 마감합니다."
            + build_cumulative_fine_summary(fine_amounts, rules_state)
        )
        print(f"{target_str} 전원 면제일 마감 안내 완료.")
        return

    rules_state = None
    if new_rules:
        result, fine_amounts, rules_state = close_day(
            target, members.values(),
            {members[user_id] for user_id in submitted_at},
            {members[user_id] for user_id in token_requests},
            {members[user_id] for user_id in study_participants},
        )
        approved = [user_id for user_id, name in members.items() if name in result["approved"]]
        charges = {user_id: result["charged"][name] for user_id, name in members.items()
                   if name in result["charged"]}
    else:
        approved = [user_id for user_id in members if user_id in token_requests and user_id not in submitted_at]
        charges = {user_id: FIXED_FINE_AMOUNT for user_id in members
                   if user_id not in submitted_at and user_id not in approved}
        fine_amounts = record_misses(target, list(charges))

    exemption_summary = build_exemption_summary(approved, limited=new_rules)
    if new_rules:
        for label, names in (
            ("면제권 잔여분 없음", result["denied"]),
            ("아침 스터디 5회 달성 · 면제권 +1장", result["rewards"]),
        ):
            if names:
                exemption_summary += f"\n\n*{label}*\n" + ", ".join(names)
    cumulative_summary = build_cumulative_fine_summary(fine_amounts, rules_state)

    if not charges:
        ranked = sorted(submitted_at.items(), key=lambda item: item[1])
        highlight = ""
        if len(ranked) == 1:
            user_id, timestamp = ranked[0]
            highlight = f"\n\n🥇 *오늘의 인증자*: <@{user_id}> ({format_submit_time(timestamp, target)} 제출)"
        elif ranked:
            first_id, first_ts = ranked[0]
            last_id, last_ts = ranked[-1]
            highlight = (
                f"\n\n🥇 *오늘의 얼리버드*: <@{first_id}> ({format_submit_time(first_ts, target)} 제출)\n"
                f"🏃 *오늘의 막차 탑승객*: <@{last_id}> ({format_submit_time(last_ts, target)} 제출)"
            )

        title = "마감 완료" if approved else "전원 제출 완료"
        text = (
            f"🎉 *[{target_str} 분량] {title}!* 🎉\n"
            "모두 고생 많으셨습니다! 오늘 하루도 화이팅입니다 💪"
            + highlight
            + exemption_summary
            + cumulative_summary
        )
    else:
        fine_lines = [
            f"  • <@{user_id}> ({members[user_id]}): 이번 *{fine:,}원*"
            for user_id, fine in charges.items()
        ]
        total = sum(charges.values())
        heading = "이번 미제출 기록" if new_rules else f"이번 미제출 기록: 1인당 {FIXED_FINE_AMOUNT:,}원"
        text = (
            f"🚨 *[{target_str} 분량] 인증 마감* 🚨\n"
            "마감 시간(오전 9시 9분)이 지났습니다.\n\n"
            f"💸 *{heading}*\n"
            + "\n".join(fine_lines)
            + f"\n\n이번 발생액 합계: *{total:,}원*\n"
            "지금 송금하지 않아도 됩니다. 누적 벌금액을 기록해 두었다가 "
            "추후 회식·모임 비용을 나눌 때 한 번에 정산할게요."
            + exemption_summary
            + cumulative_summary
        )

    post_message(text)
    print(f"{target_str} 검사 완료. 제출 {len(submitted_at)}명, 면제 {len(approved)}명, 미제출 {len(charges)}명.")


if __name__ == "__main__":
    check_and_notify()
