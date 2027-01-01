from datetime import date


# 2기 운영 설정
SLACK_CHANNEL_ID = "C0C562P5YK0"
STUDY_START_DATE = date(2026, 10, 1)
SERVICE_END_DATE = None  # 종료일이 정해지면 date(YYYY, M, D)로 변경
MIDNIGHT_REPORT_ENABLED = False
FIXED_FINE_AMOUNT = 1_000
NEW_RULES_START_DATE = date(2026, 12, 14)
RULES_ANNOUNCEMENT_DATE = date(2026, 12, 11)
FINE_STEP = 500
STUDY_REWARD_COUNT = 5

# Slack ID가 확인된 인원만 자동 검사 대상에 포함한다.
MEMBERS = {
    "U0BGQCYEUD6": "양승환",
    "U0C5C6M0GQH": "김건우",
    "U0C5FH37PL4": "이지민",
    "U0C64JTD2TA": "이대주",
    "U0C64JQ3QRE": "권유현",
    "U0C5C69MPKK": "송준수",
    "U0C5A3T04UA": "오진호",
    "U0C6VD4LY3S": "김수현",
    "U0C5SPBRHKQ": "홍상우",
}

# 멤버별 검사 시작일. 김수현·홍상우도 2기 첫날부터 참여했다.
MEMBER_START_DATES = {
    "U0C6VD4LY3S": date(2026, 10, 1),
    "U0C5SPBRHKQ": date(2026, 10, 1),
}

# 검사 제외가 시작되는 분량 날짜. 누적 벌금 명단에는 계속 남긴다.
MEMBER_END_DATES = {
    "U0C6VD4LY3S": date(2026, 12, 15),
}

PENDING_MEMBERS = ()


def active_members(target_date):
    return {
        user_id: name for user_id, name in MEMBERS.items()
        if target_date >= MEMBER_START_DATES.get(user_id, STUDY_START_DATE)
        and target_date < MEMBER_END_DATES.get(user_id, date.max)
    }

# 평일 공휴일 및 대체공휴일. 주말은 정기 검사 대상에서 제외한다.
FULL_EXEMPT_DATES = {
    date(2026, 10, 5): "개천절 대체공휴일",
    date(2026, 10, 9): "한글날",
    date(2026, 12, 25): "성탄절",
    # https://astro.kasi.re.kr/kor/life/post/calendarData?year=2027
    date(2027, 1, 1): "신정",
    date(2027, 2, 8): "설 연휴",
    date(2027, 2, 9): "설날 대체공휴일",
    date(2027, 3, 1): "삼일절",
    date(2027, 5, 3): "노동절 대체공휴일",
    date(2027, 5, 5): "어린이날",
    date(2027, 5, 13): "부처님오신날",
    date(2027, 7, 19): "제헌절 대체공휴일",
    date(2027, 8, 16): "광복절 대체공휴일",
    date(2027, 9, 14): "추석 연휴",
    date(2027, 9, 15): "추석",
    date(2027, 9, 16): "추석 연휴",
    date(2027, 10, 4): "개천절 대체공휴일",
    date(2027, 10, 11): "한글날 대체공휴일",
    date(2027, 12, 27): "성탄절 대체공휴일",
}
