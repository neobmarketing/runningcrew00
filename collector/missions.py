"""업그레이드 미션 자동 판정 — missions.js 기준표로 회차(2주)마다 점검·미션 배정·반영 판정.

회차 r = r*2-1, r*2 주차. 1회차가 끝나면 2회차 미션이 나오고, 2회차 글·영상으로 그 미션 반영 여부를 본다.
기록에 남는 것 없이 매번 글·영상 목록으로 처음부터 다시 계산한다 (같은 입력이면 같은 결과).
"""
import re
from collections import Counter


def _items(items, ch):
    return [i for i in items if ch == "all" or i["ch"] == ch]


def measure(rule, items, crew, private):
    """기준 하나의 값. 해당 콘텐츠가 없거나 판정할 수 없으면 None"""
    rid, its = rule["id"], _items(items, rule["ch"])
    if not its:
        return None
    blog = [i for i in its if i["ch"] == "blog"]
    if rid == "disclosure":
        known = [i for i in blog if i.get("disc") is not None]
        return round(sum(1 for i in known if i["disc"]) / len(known) * 100) if known else None
    if rid == "region":
        words = [w.strip() for w in re.split(r"[,\s]+", private.get("region", "")) if w.strip()]
        if not words:
            return None
        return round(sum(1 for i in its if any(w in i["title"] for w in words)) / len(its) * 100)
    if rid == "chars":
        v = [i["chars"] for i in blog if i.get("chars") is not None]
        return round(sum(v) / len(v)) if v else None
    if rid == "photos":
        v = [i["imgs"] for i in blog if i.get("imgs") is not None]
        return round(sum(v) / len(v), 1) if v else None
    if rid == "spread":
        per = Counter((i["ch"], i["date"][:10]) for i in its)
        return max(per.values())
    if rid == "mix":
        if not crew.get("youtube"):
            return None
        k = Counter(i.get("kind") for i in its)
        return min(k.get("쇼츠", 0), k.get("영상", 0))
    if rid == "reactions":
        v = [(i.get("likes") or 0) + (i.get("comments") or 0) for i in blog]
        return round(sum(v) / len(v), 1) if v else None
    return None


def passes(rule, value, level):
    if value is None:
        return None
    return value <= level if rule.get("lower") else value >= level


def mission_text(rule, level):
    return rule["mission"].replace("{level}", f"{level:g}")


def _fmt(v, unit):
    if v is None:
        return "-"
    return (f"{v:,}" if isinstance(v, int) else f"{v:g}") + unit


def draft_feedback(nick, r, start, end, ws, checks, rules, mission, next_m, last):
    """기준표로 쓰는 피드백 초안 — 진행자가 고친 뒤 '확정'해야 크루에게 보인다"""
    md = lambda d: f"{int(d[5:7])}/{int(d[8:10])}"
    lines = [f"{nick}님, {r}회차({md(start)}~{md(end)}) 피드백입니다.", ""]
    got = sum(min(w[ch][0], w[ch][1]) for w in ws for ch in ("blog", "yt"))
    goal = sum(w[ch][1] for w in ws for ch in ("blog", "yt"))
    parts = [f"{name} {sum(w[ch][0] for w in ws)}/{sum(w[ch][1] for w in ws)}개"
             for ch, name in (("blog", "블로그"), ("yt", "유튜브")) if sum(w[ch][1] for w in ws)]
    if goal:
        rate = round(got / goal * 100)
        tail = ("목표를 모두 채웠습니다. 이 페이스면 완주까지 문제없습니다." if got >= goal else
                f"{goal - got}개가 모자랐습니다. 예약 발행을 걸어 두면 바쁜 주에도 빠지지 않습니다.")
        lines.append(f"■ 발행: {' · '.join(parts)} (달성률 {rate}%). {tail}")
    if mission and mission.get("text"):
        res = mission.get("result")
        rule = next((x for x in rules if x["id"] == mission.get("rule")), None)
        if res == "반영":
            lines.append(f"■ 지난 미션 \"{mission['text']}\" → 반영했습니다" + (f" ({_fmt(mission.get('value'), rule['unit'])})." if rule else "."))
        elif res == "미반영":
            lines.append(f"■ 지난 미션 \"{mission['text']}\" → 아직 반영되지 않았습니다 (지금 {_fmt(mission.get('value'), rule['unit'])}, 기준 {mission['level']:g}{rule['unit']}). 기준을 조금 낮춰 한 번 더 도전합니다.")
        else:
            lines.append(f"■ 지난 미션 \"{mission['text']}\" → 진행자가 확인합니다.")
    good = [(x, c) for x, c in zip(rules, checks) if c["pass"] and x.get("good")]
    if good:
        lines.append("■ 잘한 점")
        lines += ["- " + x["good"].replace("{value}", _fmt(c["value"], x["unit"])) for x, c in good[:2]]
    bad = [(x, c) for x, c in zip(rules, checks) if c["pass"] is False]
    if next_m and next_m.get("rule"):   # 다음 미션 기준을 맨 앞에
        bad.sort(key=lambda t: t[0]["id"] != next_m["rule"])
    if bad:
        lines.append("■ 보완할 점")
        lines += [f"- {x['name']}: 지금 {_fmt(c['value'], x['unit'])}, 기준 {c['level']:g}{x['unit']}{' 이하' if x.get('lower') else ' 이상'}. {x.get('why', '')}".rstrip()
                  for x, c in bad[:2]]
    if not any(c["pass"] is not None for c in checks):
        lines.append("■ 이번 2주는 점검할 글·영상이 없었습니다. 다음 2주는 주간 목표 개수부터 채워 보세요.")
    if last:
        lines.append("■ 마지막 회차까지 완주했습니다. 수고 많으셨습니다.")
    else:
        lines.append("■ 다음 2주 미션은 아래 미션 칸을 확인해 주세요.")
    return "\n".join(lines)


def rounds(cfg_missions, cohort, weeks, items, crew, private, today_iso):
    """회차별 [점검표, 받은 미션, 반영 결과, 피드백] 목록"""
    rules, rw = cfg_missions["rules"], cfg_missions.get("roundWeeks", 2)
    feedback = private.get("feedback", {})   # {"회차": {"text": 피드백, "mission": 다음 회차 미션 직접 지정, "ok": 확정(크루 공개)}}
    n = (len(weeks) + rw - 1) // rw
    out, given, done_rules, next_m = [], {}, set(), None
    for r in range(1, n + 1):
        ws = weeks[(r - 1) * rw: r * rw]
        start, end = ws[0]["start"], ws[-1]["end"]
        state = "done" if all(w["state"] == "done" for w in ws) else ("later" if all(w["state"] == "later" for w in ws) else "now")
        its = [i for i in items if start <= i["date"][:10] <= end]
        checks = []
        for rule in rules:
            v = measure(rule, its, crew, private)
            checks.append({"id": rule["id"], "name": rule["name"], "check": rule["check"], "unit": rule["unit"],
                           "value": v, "level": rule["levels"][0], "pass": passes(rule, v, rule["levels"][0])})
        m = next_m
        if m and m.get("rule"):
            rule = next(x for x in rules if x["id"] == m["rule"])
            v = measure(rule, its, crew, private)
            ok = passes(rule, v, m["level"])
            m = {**m, "value": v,
                 "result": ("진행 중" if state != "done" else "해당 없음") if ok is None else
                           (("반영" if ok else "미반영") if state == "done" else ("반영 중" if ok else "진행 중"))}
            if state == "done" and ok:
                done_rules.add(rule["id"])
        elif m:
            m = {**m, "result": "진행자 확인"}
        fb = feedback.get(str(r)) or {}
        row = {"round": r, "start": start, "end": end, "state": state, "checks": checks, "mission": m,
               "feedback": fb.get("text", ""), "confirmed": bool(fb.get("ok")), "ws": ws}
        out.append(row)
        # 다음 회차 미션 (이번 회차가 끝났을 때만 정해진다)
        next_m = None
        if state != "done" or r == n:
            continue
        custom = (feedback.get(str(r)) or {}).get("mission", "").strip()
        if custom:
            next_m = {"rule": None, "text": custom, "by": "진행자"}
            continue
        if m and m.get("rule") and m.get("result") == "미반영":
            rule = next(x for x in rules if x["id"] == m["rule"])
            li = min(rule["levels"].index(m["level"]) + 1 if m["level"] in rule["levels"] else 0, len(rule["levels"]) - 1)
            lv = rule["levels"][li]
            next_m = {"rule": rule["id"], "name": rule["name"], "level": lv, "text": mission_text(rule, lv), "by": "자동", "retry": True}
            continue
        for rule, c in zip(rules, checks):
            if c["pass"] is False and rule["id"] not in done_rules:
                lv = rule["levels"][0]
                next_m = {"rule": rule["id"], "name": rule["name"], "level": lv, "text": mission_text(rule, lv), "by": "자동"}
                break
        if next_m is None:
            if all(c["pass"] is None for c in checks):   # 이 회차에 올린 글·영상이 없어 잴 것이 없음
                next_m = {"rule": None, "text": "먼저 주간 목표 개수부터 채워 보세요. 예약 발행을 걸어 두면 바쁜 주에도 빠지지 않습니다.", "by": "자동"}
            else:
                next_m = {"rule": None, "text": "기준표를 모두 채웠습니다. 지금 페이스를 그대로 이어가세요.", "by": "자동"}
    for i, row in enumerate(out):
        ws = row.pop("ws")
        if row["state"] == "done":
            nxt = out[i + 1]["mission"] if i + 1 < len(out) else None
            row["draft"] = draft_feedback(crew.get("nick", ""), row["round"], row["start"], row["end"], ws,
                                          row["checks"], rules, row["mission"], nxt, i + 1 == len(out))
    return out


def crew_copy(rows):
    """크루 화면용: 진행자가 확정한 피드백과, 확정된 회차 다음에 나온 미션만 남긴다"""
    out = []
    for i, row in enumerate(rows):
        row = {k: v for k, v in row.items() if k != "draft"}
        if not row["confirmed"]:
            row["feedback"] = ""
            if row["state"] == "done":
                row["pending"] = True                    # 피드백·다음 미션 준비 중
        prev_ok = i == 0 or rows[i - 1]["confirmed"]
        if not prev_ok and row["mission"]:
            row["mission"] = None
            row["missionPending"] = True
        out.append(row)
    return out
