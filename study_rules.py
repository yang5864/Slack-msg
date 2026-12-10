"""12월 14일부터 적용하는 일일 검사와 상태 저장."""

import base64
import json

from config import FINE_STEP, FIXED_FINE_AMOUNT, NEW_RULES_START_DATE, STUDY_REWARD_COUNT
from miss_tracker import STATE_PATH, _github_context, _headers, load_amounts


RULES_STATE_PATH = "study_rules_state.json"


def month_number(day):
    return day.year * 12 + day.month


def apply_day(state, amounts, target, names, submitted, requested, participated):
    """인증일 순서로 처리하고 재실행에서는 저장된 결과를 돌려준다."""
    day = target.isoformat()
    if state["last_date"] == day:
        return state["result"], False
    if state["last_date"] and state["last_date"] > day:
        raise RuntimeError(f"{day} 분량보다 이후 검사 기록이 이미 있습니다.")

    month = month_number(target)
    result = {"approved": [], "denied": [], "charged": {}, "rewards": []}
    for name in names:
        member = state["members"].setdefault(name, {
            "next_fine": FIXED_FINE_AMOUNT, "tokens": 0, "base_sessions": 0,
            "granted_month": month_number(NEW_RULES_START_DATE) - 1,
        })
        if member["granted_month"] < month:
            member["tokens"] += month - member["granted_month"]
            member["granted_month"] = month

        if name in submitted:
            if name in participated:
                if member["next_fine"] > FIXED_FINE_AMOUNT:
                    member["next_fine"] = max(FIXED_FINE_AMOUNT, member["next_fine"] - FINE_STEP)
                else:
                    member["base_sessions"] += 1
                    if member["base_sessions"] == STUDY_REWARD_COUNT:
                        member["base_sessions"] = 0
                        member["tokens"] += 1
                        result["rewards"].append(name)
            continue
        if name in requested:
            if member["tokens"]:
                member["tokens"] -= 1
                result["approved"].append(name)
                continue
            result["denied"].append(name)

        fine = member["next_fine"]
        result["charged"][name] = fine
        amounts[name] = amounts.get(name, 0) + fine
        member["next_fine"] += FINE_STEP

    state.update(last_date=day, result=result)
    return result, True


def close_day(target, names, submitted, requested, participated):
    import requests

    token, repository = _github_context()
    headers = _headers(token)
    api = f"https://api.github.com/repos/{repository}"
    branch = requests.get(f"{api}/branches/main", headers=headers, timeout=20)
    branch.raise_for_status()
    head = branch.json()["commit"]["sha"]
    response = requests.get(
        f"{api}/contents/{RULES_STATE_PATH}", headers=headers, params={"ref": head}, timeout=20,
    )
    response.raise_for_status()
    state = json.loads(base64.b64decode(response.json()["content"]))
    amounts, _ = load_amounts(head)
    result, changed = apply_day(state, amounts, target, names, submitted, requested, participated)
    if changed:
        additions = [
            {"path": path, "contents": base64.b64encode(
                (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
            ).decode()}
            for path, data in ((STATE_PATH, amounts), (RULES_STATE_PATH, state))
        ]
        response = requests.post(
            "https://api.github.com/graphql", headers=headers, timeout=20,
            json={
                "query": "mutation($input: CreateCommitOnBranchInput!) {"
                         " createCommitOnBranch(input: $input) { commit { oid } } }",
                "variables": {"input": {
                    "branch": {"repositoryNameWithOwner": repository, "branchName": "main"},
                    "expectedHeadOid": head,
                    "message": {"headline": f"Close study day {target}"},
                    "fileChanges": {"additions": additions},
                }},
            },
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors") or not payload.get("data", {}).get("createCommitOnBranch"):
            raise RuntimeError(f"{target} 검사 결과 저장 실패: {payload.get('errors')}")
    return result, amounts, state["members"]
