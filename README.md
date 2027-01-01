# Tetz Bot — 알고리즘 스터디 2기

Slack 알고리즘 스터디의 인증글, 자정 현황, 다음날 마감 결과를 자동으로 안내하는 봇입니다.

- 2기 시작일: 2026-10-01
- Slack 채널: `C0C562P5YK0`
- 운영자·개발자: 양승환
- 1기 운영 기간: 2026-03-23 ~ 2026-08-26

## 운영 일정

모든 GitHub Actions 워크플로우는 자체 `schedule` 없이 cron-job.org의 `workflow_dispatch` 호출로 실행합니다.

| 시각(KST) | 스크립트 | 역할 |
|---|---|---|
| 00:00 | `midnight_report.py` | 전날 제출 현황 중간 점검 (현재 꺼짐) |
| 09:09 | `check_slack.py` | 전날 최종 제출·면제 확인 및 벌금 안내 |
| 09:10 | `send_slack.py` | 당일 인증 스레드 개설 |

자정 점검을 다시 켜려면 `config.py`의 `MIDNIGHT_REPORT_ENABLED`를 `True`로 바꿉니다.

## 2기 규칙

- 인증 이미지가 첨부된 스레드 댓글만 제출로 인정합니다.
- 벌금 계좌로 즉시 송금하지 않습니다. 누적 벌금액을 기록하고 추후 회식·모임 비용을 나눌 때 정산합니다.
- 12월 13일 분량까지는 고정 벌금 1,000원과 무제한 면제권이 적용됩니다.
- 12월 14일 분량부터는 전원 다음 벌금 1,000원으로 시작합니다. 미제출 때마다 현재 금액을 부과하고, 다음 벌금은 500원 증가합니다.
- 매월 면제권 1장을 지급하며 남은 장수는 이월됩니다. 인증 사진을 제출하지 않은 사람이 `면제권 사용`을 남기면 1장을 사용합니다.
- 면접·특별 사유 공가는 사진을 첨부하면 봇이 일반 인증으로 집계합니다. 인정 여부는 운영진이 판단하며, 인정된 공가에 횟수 제한은 없습니다.
- 인증 사진을 첨부한 같은 댓글에 `스터디 참여`를 적으면 당일 1회, 다음 벌금이 500원 감소합니다(최저 1,000원). 이미 1,000원인 상태에서 참여한 날을 5회 모으면 면제권 1장을 받습니다.
- 다음날 09:09 최종 안내에는 누적 벌금액, 다음 벌금 및 남은 면제권을 표시합니다. 누적 벌금액 내림차순이며 동액이면 멤버 등록 순서를 유지합니다.
- 2026년 10~12월과 [2027년 월력요항](https://astro.kasi.re.kr/kor/life/post/calendarData?year=2027)의 평일 공휴일·대체공휴일은 전원 면제입니다. 다음날 마감 시 벌금 부과와 면제권 차감 없이 처리합니다.
- 아직 Slack ID가 없는 인원은 자동 검사 대상에서 제외됩니다.

검사 대상과 적용 날짜는 `config.py`에서 관리합니다. 김수현 님은 2026년 12월 15일 분량부터 검사 대상에서 제외되며, 미납 벌금은 누적 현황에 표시됩니다.

## 설정

새 Slack 워크스페이스에 앱을 설치하고 대상 채널에 봇을 참여시킵니다.

- Bot Token Scope: `chat:write`
- Bot Token Scope: `channels:history` — 공개 채널인 경우
- Bot Token Scope: `groups:history` — 비공개 채널인 경우

게시와 채널·스레드 조회 모두 Bot Token으로 처리합니다.

GitHub Actions Secret에는 새 워크스페이스에서 발급된 토큰 하나를 등록합니다.

| Secret | 용도 |
|---|---|
| `SLACK_BOT_TOKEN` | 새 워크스페이스의 Bot User OAuth Token (`xoxb-...`) |

채널 ID는 비밀값이 아니므로 `config.py`의 `SLACK_CHANNEL_ID`에 저장합니다.

누적 벌금액은 `miss_counts.v2.json`에 사용자 이름별 원 단위 금액으로만 저장합니다. 12월 14일부터는 `study_rules_state.json`에 마지막 검사 결과를 함께 저장해 재실행 시 중복 반영을 막습니다. `check-slack.yml`은 자동 발급되는 `GITHUB_TOKEN`으로 두 파일을 갱신하며 `contents: write` 권한을 사용합니다.

## 로컬 실행

```bash
pip install requests

SLACK_BOT_TOKEN=xoxb-... python send_slack.py
SLACK_BOT_TOKEN=xoxb-... python midnight_report.py
SLACK_BOT_TOKEN=xoxb-... GITHUB_TOKEN=... GITHUB_REPOSITORY=yang5864/Slack-msg python check_slack.py
```

테스트:

```bash
python -m unittest discover -s tests -v
```

## 파일 구조

- `config.py`: 채널, 운영 기간, 멤버, 벌금과 면제 규칙
- `slack_utils.py`: Slack API 공통 호출과 오류 처리
- `send_slack.py`: 아침 인증글
- `midnight_report.py`: 자정 중간 점검
- `check_slack.py`: 다음날 최종 검사
- `miss_tracker.py`: 이름별 누적 벌금액 갱신과 중복 실행 확인
- `miss_counts.v2.json`: 2기 이름별 누적 벌금액
- `study_rules_state.json`: 12월 14일부터 적용되는 다음 벌금, 면제권, 참여 횟수 및 마지막 검사 결과. 누적 벌금액 파일과 같은 커밋으로 갱신됩니다.
- `state.v1.json`: 1기 종료 시점 상태의 읽기 전용 보관본
