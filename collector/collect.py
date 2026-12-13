"""러닝크루 발행 집계 — crews.js 의 크루별 블로그·유튜브를 읽어 records.js 를 다시 쓴다.

GitHub Actions가 매일 23:30(한국) 실행한다. 로그인·열쇠 없이 공개 정보만 읽는다.
  - 네이버 블로그
      · 글 목록(m.blog.naver.com 공개 API) → 기수 기간 글마다 본문을 열어 글자 수(공백 제외)·사진 수 확인
        인정 = 전체공개 + 1,000자 이상 + 사진 1장 이상
      · 글별 공감·댓글·공유, 블로그 이웃 수·누적 방문자, 일별 방문자(최근 5일씩 쌓임)
  - 유튜브
      · 채널 공개 영상 목록(RSS, 최근 15개) → 공개 영상만 나오므로 비공개·일부공개는 자연히 빠짐
      · 영상별 조회수(RSS), 채널 구독자 수(채널 페이지 표시값, 1만 넘으면 '6.1만'처럼 반올림)
      · 영상 길이(30초 이상)는 공개 페이지에서 안정적으로 안 읽혀서 YouTube API 키 연결 후 판정 (지금은 표시만)
  - 주차(월~일)별 달성·미달성, 차감액, 남은 보증금 계산. 끝난 주만 차감한다.
  - 비공개(ADMIN_PASSWORD 가 있을 때): secure/store.enc(관리자 화면이 쓰는 목표·지역·크루 비밀번호·피드백)를 풀어
      주차별 달성·보증금·완주 지원금·미션(missions.js 기준표)을 계산 → 크루 비밀번호로 secure/<code>.enc, 관리자용 secure/state.enc
  - 크루별 history 에 날짜마다 [날짜, 블로그 이웃, 블로그 누적 방문자, 유튜브 구독자, 기수 영상 조회 합계] 한 줄
한 번 판정한 글은 records.js 에 남겨 다음 날 다시 열지 않는다 (목록에서 사라져도 기록 유지). 숫자(공감·조회)만 매일 새로 받는다.

사용: python collector/collect.py
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import missions
import secure

ROOT = Path(__file__).resolve().parent.parent
CREWS = ROOT / "crews.js"
DATA = ROOT / "data.js"
MISSIONS_JS = ROOT / "missions.js"
SECURE = ROOT / "secure"
STORE = SECURE / "store.enc"
STAGES = [(9, "마스터", 60000), (6, "도전", 30000), (2, "기본", 0)]
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
MISSIONS_CFG = None
YT_COOKIE = {"Cookie": "CONSENT=YES+1; SOCS=CAI"}
MIN_CHARS = 1000
MIN_IMAGES = 1
HEAD = "// collector/collect.py 가 매일 다시 쓰는 공개 파일 — 손으로 고치지 않는다. 목표·보증금·미션은 secure/ 의 잠금 파일에만 있다\nconst DATA = "


def now():
    return datetime.now(KST)


def read_js(path, name):
    text = path.read_text(encoding="utf-8")
    body = text[text.index(f"const {name} = ") + len(f"const {name} = "):].strip().rstrip(";")
    return json.loads(body)


def get(url, referer=None, extra=None, tries=3):
    headers = {"User-Agent": UA, "Accept-Language": "ko-KR", **(extra or {})}
    if referer:
        headers["Referer"] = referer
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def put_row(rows, row):
    """날짜(row[0])가 같은 줄은 바꾸고, 없으면 추가 — 날짜순"""
    return sorted([r for r in rows if r[0] != row[0]] + [row], key=lambda r: r[0])


# ───────────── 네이버 블로그 ─────────────
def blog_info(blog_id):
    ref = f"https://m.blog.naver.com/{blog_id}"
    try:
        r = json.loads(get(f"https://m.blog.naver.com/api/blogs/{blog_id}", ref))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise LookupError(f"블로그 {blog_id}: 네이버에서 찾을 수 없음 (아이디 확인)") from None
        raise
    if not r.get("isSuccess", True) or "result" not in r:
        raise LookupError(f"블로그 {blog_id}: {(r.get('error') or {}).get('message', '알 수 없는 오류')} (아이디 확인)")
    return r["result"]


def blog_visitors(blog_id):
    xml = get(f"https://blog.naver.com/NVisitorgp4Ajax.nhn?blogId={blog_id}")
    return [[f"{d[:4]}-{d[4:6]}-{d[6:]}", int(c)] for d, c in re.findall(r'id="(\d{8})" cnt="(\d+)"', xml)]


def blog_posts(blog_id, since):
    """기수 시작일 이후 글 목록 (최신순, 최대 5쪽)"""
    out, ref = [], f"https://m.blog.naver.com/{blog_id}"
    for page in range(1, 6):
        r = json.loads(get(f"https://m.blog.naver.com/api/blogs/{blog_id}/post-list?categoryNo=0&itemCount=30&page={page}", ref))
        items = r["result"]["items"]
        for i in items:
            when = datetime.fromtimestamp(i["addDate"] / 1000, KST)
            if when.date() < since:
                return out
            out.append({"logNo": str(i["logNo"]), "when": when, "title": i["titleWithInspectMessage"],
                        "public": bool(i.get("allOpenPost", True)) and not i.get("notOpen"),
                        "likes": i.get("sympathyCnt"), "comments": i.get("commentCnt"), "shares": i.get("shareCnt")})
        if len(items) < 30:
            break
    return out


def blog_body(blog_id, log_no):
    """본문 글자 수(공백 제외)와 사진 수"""
    s = get(f"https://m.blog.naver.com/PostView.naver?blogId={blog_id}&logNo={log_no}")
    i = s.find("se-main-container")
    if i < 0:
        return None, None, None
    body = s[i:]
    for stop in ('class="post_footer', "post_btn"):
        j = body.find(stop)
        if j > 0:
            body = body[:j]
            break
    paras = re.findall(r'<p class="se-text-paragraph[^"]*"[^>]*>(.*?)</p>', body, re.S)
    text = "".join(html.unescape(re.sub(r"<[^>]+>", "", p)) for p in paras)
    return (len(re.sub(r"\s", "", text)), len(re.findall(r'class="se-component se-image', body)),
            bool(re.search(r"등록\s*번호", text)))


def judge_blog(public, chars, imgs):
    if not public:
        return False, "전체공개 아님"
    if chars is None:
        return False, "본문을 읽지 못함(다음 수집 때 다시 확인)"
    if chars < MIN_CHARS:
        return False, f"글자 수 {chars:,}자 (1,000자 미만)"
    if imgs < MIN_IMAGES:
        return False, "사진 없음"
    return True, ""


# ───────────── 유튜브 ─────────────
def channel_page(handle):
    try:
        return get(f"https://www.youtube.com/{handle}", extra=YT_COOKIE)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise LookupError(f"유튜브 {handle}: 채널을 찾을 수 없음 (주소 확인)") from None
        raise


def channel_id(page, handle):
    m = re.search(r'"externalId":"(UC[\w-]{22})"', page) or re.search(r'"channelId":"(UC[\w-]{22})"', page)
    if not m:
        raise LookupError(f"유튜브 {handle}: 채널을 찾지 못함 (주소 확인)")
    return m.group(1)


def subscribers(page):
    """'구독자 6.1만명' → (61000, '6.1만') · 못 읽으면 (None, None)"""
    m = re.search(r"구독자 ([0-9.,]+)([만천]?)명", page)
    if not m:
        return None, None
    n = float(m.group(1).replace(",", "")) * {"만": 10000, "천": 1000, "": 1}[m.group(2)]
    return int(round(n)), m.group(1) + m.group(2)


def yt_videos(cid, since):
    s = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", s, re.S):
        when = datetime.fromisoformat(re.search(r"<published>(.*?)<", e).group(1)).astimezone(KST)
        if when.date() < since:
            continue
        link = re.search(r'<link rel="alternate" href="(.*?)"', e).group(1)
        views = re.search(r'<media:statistics views="(\d+)"', e)
        out.append({"id": re.search(r"<yt:videoId>(.*?)<", e).group(1), "when": when,
                    "title": html.unescape(re.search(r"<title>(.*?)</title>", e, re.S).group(1)),
                    "url": link, "kind": "쇼츠" if "/shorts/" in link else "영상",
                    "views": int(views.group(1)) if views else None})
    return out


# ───────────── 진행 기간·주차 ─────────────
def period(cohort):
    """진행 기간 (시작일, 종료일). 종료일이 없으면 시작일 + weeks주"""
    start = date.fromisoformat(cohort["start"])
    end = date.fromisoformat(cohort["end"]) if cohort.get("end") else start + timedelta(days=7 * cohort["weeks"] - 1)
    return start, end


def week_spans(cohort):
    """시작일부터 7일씩 끊은 주차. 마지막 주는 종료일까지만 (짧을 수 있음)"""
    start, end = period(cohort)
    spans, ws = [], start
    while ws <= end:
        spans.append((ws, min(ws + timedelta(days=6), end)))
        ws += timedelta(days=7)
    return spans


def daily_rule(rows):
    """채널마다 하루 1개만 인정: 기준을 통과한 글·영상 중 그날 가장 먼저 올린 1개만 ok"""
    seen = set()
    for it in sorted(rows, key=lambda x: x["date"]):
        it.setdefault("ok0", it["ok"])
        it.setdefault("why0", it["reason"])
        key = (it["ch"], it["date"][:10])
        if it["ok0"] and key in seen:
            it["ok"], it["reason"] = False, "같은 날 이미 1개 인정됨 (채널별 하루 1개만 인정)"
        else:
            it["ok"], it["reason"] = it["ok0"], it["why0"]
            if it["ok0"]:
                seen.add(key)
    return rows


def weeks_of(cohort, items, goal, today):
    rows = []
    for w, (ws, we) in enumerate(week_spans(cohort)):
        days = (we - ws).days + 1
        state = "done" if we < today else ("now" if ws <= today else "later")
        row = {"week": w + 1, "start": ws.isoformat(), "end": we.isoformat(), "state": state, "days": days}
        miss = 0
        for ch in ("blog", "yt"):
            g = min(goal.get(ch, 0), days)      # 하루 1개만 인정이므로 짧은 주는 날수까지만
            n = sum(1 for it in items if it["ch"] == ch and it["ok"] and ws.isoformat() <= it["date"][:10] <= we.isoformat())
            row[ch] = [n, g]
            if state == "done":
                miss += max(0, g - n)
        row["miss"] = miss if state == "done" else None
        rows.append(row)
    return rows


def collect_crew(c, prev, cohort, since, today, until=None):
    """크루 한 명 수집 → (기록, 실패 채널 목록)"""
    known = {it["url"]: it for it in prev.get("items", [])
             # 운영 아이디를 바꾸면 옛 채널 글은 빼고 새로 센다
             if (it["ch"] == "blog" and c.get("blog") and f"blog.naver.com/{c['blog']}/" in it["url"])
             or (it["ch"] == "yt" and c.get("youtube") and prev.get("youtubeHandle") == c["youtube"])}
    items, errors, failed = dict(known), [], []
    stats = {"blog": {}, "yt": {}}
    visitors = prev.get("visitors", []) if prev.get("blogId") == c.get("blog") else []
    history = prev.get("history", [])
    cid = prev.get("channelId") if prev.get("youtubeHandle") == c.get("youtube") else None

    if c.get("blog"):
        try:
            info = blog_info(c["blog"])
            stats["blog"] = {"name": info.get("blogName"), "neighbors": info.get("subscriberCount"),
                             "visitorsTotal": info.get("totalVisitorCount")}
            for row in blog_visitors(c["blog"]):
                visitors = put_row(visitors, row)
            for p in blog_posts(c["blog"], since):
                url = f"https://blog.naver.com/{c['blog']}/{p['logNo']}"
                old = known.get(url)
                if old and not old["reason"].startswith("본문을 읽지 못함") and "disc" in old:
                    old.update(likes=p["likes"], comments=p["comments"], shares=p["shares"], title=p["title"])
                    continue
                chars, imgs, disc = blog_body(c["blog"], p["logNo"])
                ok, why = judge_blog(p["public"], chars, imgs)
                items[url] = {"ch": "blog", "date": p["when"].strftime("%Y-%m-%d %H:%M"), "title": p["title"],
                              "url": url, "ok": ok, "reason": why, "chars": chars, "imgs": imgs, "disc": disc,
                              "likes": p["likes"], "comments": p["comments"], "shares": p["shares"]}
                time.sleep(0.5)
        except Exception as e:  # 한 크루가 실패해도 나머지는 계속
            errors.append(str(e))
            failed.append("블로그")

    if c.get("youtube"):
        try:
            page = channel_page(c["youtube"])
            cid = cid or channel_id(page, c["youtube"])
            subs, subs_txt = subscribers(page)
            stats["yt"] = {"subs": subs, "subsText": subs_txt}
            for v in yt_videos(cid, since):
                if v["url"] in items:
                    items[v["url"]].update(views=v["views"], title=v["title"])
                    continue
                items[v["url"]] = {"ch": "yt", "date": v["when"].strftime("%Y-%m-%d %H:%M"), "title": v["title"],
                                   "url": v["url"], "ok": True, "reason": "", "kind": v["kind"], "views": v["views"]}
        except Exception as e:
            errors.append(str(e))
            failed.append("유튜브")

    # 진행 기간 안의 글·영상만 남기고, 채널별 하루 1개 규칙 적용
    rows = [it for it in items.values() if since.isoformat() <= it["date"][:10] <= (until or today).isoformat()]
    rows = sorted(daily_rule(rows), key=lambda it: it["date"], reverse=True)
    yt_views = sum(it.get("views") or 0 for it in rows if it["ch"] == "yt")
    history = put_row(history, [today.isoformat(), stats["blog"].get("neighbors"), stats["blog"].get("visitorsTotal"),
                                stats["yt"].get("subs"), yt_views if c.get("youtube") else None])
    return {
        "blogId": c.get("blog"), "youtubeHandle": c.get("youtube"), "channelId": cid,
        "items": rows, "errors": errors, "stats": stats, "visitors": visitors, "history": history,
        "checked": now().strftime("%Y-%m-%d %H:%M")}, failed


# ───────────── 비공개 계산 (목표·보증금·미션) ─────────────
def private_view(c, pub, cohort, priv, today):
    """크루 한 명의 비공개 화면 내용 (잠가서 secure/<code>.enc 로 나간다)"""
    g = priv.get("goal", {})
    goal = {}
    if c.get("blog"):
        goal["blog"] = int(g.get("blog") or 2)
    if c.get("youtube"):
        goal["yt"] = int(g.get("yt") or 2)
    weeks = weeks_of(cohort, pub["items"], goal, today)
    weekly = sum(goal.values())
    slots = sum(w["blog"][1] + w["yt"][1] for w in weeks)          # 기간 전체 목표 개수
    deposit = min(cohort["depositCap"], slots * cohort["perMiss"])
    missed = sum(w["miss"] for w in weeks if w["miss"] is not None)
    deducted = min(deposit, missed * cohort["perMiss"])
    stage = next(s for s in STAGES if weekly >= s[0]) if weekly >= 2 else STAGES[-1]
    return {"code": c["code"], "nick": c["nick"], "goal": goal, "weekly": weekly, "stage": stage[1], "support": stage[2],
            "region": priv.get("region", ""), "weeks": weeks, "deposit": deposit, "missed": missed, "deducted": deducted,
            "remaining": deposit - deducted, "perfect": missed == 0, "slots": slots,
            "rounds": missions.rounds(MISSIONS_CFG, cohort, weeks, pub["items"], {**c, "nick": c["nick"]}, priv, today.isoformat()),
            "updated": now().strftime("%Y-%m-%d %H:%M")}


def main(only=None):
    global MISSIONS_CFG
    MISSIONS_CFG = read_js(MISSIONS_JS, "MISSIONS")
    cfg = read_js(CREWS, "CONFIG")
    cohort = cfg["cohort"]
    since, until = period(cohort)   # 진행 기간 안에 올린 글·영상만 센다
    old = read_js(DATA, "DATA") if DATA.exists() else {"crews": {}}
    today = now().date()
    out, failed = {"cohort": cohort["name"], "period": [since.isoformat(), until.isoformat()], "crews": {}}, []
    for c in cfg["crews"]:
        prev = old.get("crews", {}).get(c["code"], {})
        if only and c["code"] not in only and prev:   # 일부 크루만 다시 집계할 때 나머지는 그대로
            out["crews"][c["code"]] = prev
            continue
        rec, bad = collect_crew(c, prev, cohort, since, today, until)
        out["crews"][c["code"]] = rec
        failed += [f"{c['nick']} {b}" for b in bad]
        print(f"{c['nick']}: 글·영상 {len(rec['items'])}개 · 오류 {len(rec['errors'])}", flush=True)

    # ── 비공개: 관리자 비밀번호로 store(목표·지역·크루 비밀번호·피드백)를 풀어 크루별 화면을 잠가 만든다
    admin = os.environ.get("ADMIN_PASSWORD", "").strip()
    team = {"crews": len(cfg["crews"]), "posts": sum(sum(1 for i in r["items"] if i["ok"]) for r in out["crews"].values())}
    if not admin:
        print("ADMIN_PASSWORD 가 없어 비공개 화면(목표·보증금·미션)은 만들지 않음 (Settings > Secrets 확인)", flush=True)
    else:
        SECURE.mkdir(exist_ok=True)
        if STORE.exists():
            store = secure.unlock(json.loads(STORE.read_text(encoding="utf-8")), admin)
        else:   # 처음: 빈 store 를 만든다 (관리자 화면에서 목표·비밀번호를 채운다)
            store = {"crews": {}}
            STORE.write_text(json.dumps(secure.lock(store, admin)), encoding="utf-8")
            print("secure/store.enc 를 새로 만들었습니다 — 관리자 화면에서 크루 목표·비밀번호를 정하세요", flush=True)
        views, rate_n, rate_g, donated = {}, 0, 0, 0
        for c in cfg["crews"]:
            priv = store.get("crews", {}).get(c["code"], {})
            v = private_view(c, out["crews"][c["code"]], cohort, priv, today)
            views[c["code"]] = v
            donated += v["deducted"]
            w = next((x for x in v["weeks"] if x["state"] == "now"), None)
            if w:
                for ch in ("blog", "yt"):
                    rate_n += min(w[ch][0], w[ch][1])
                    rate_g += w[ch][1]
            pw = (priv.get("password") or "").strip()
            target = SECURE / f"{c['code']}.enc"
            if pw:
                mine = {**v, "rounds": missions.crew_copy(v["rounds"])}
                mine.pop("region", None)
                target.write_text(json.dumps(secure.lock(mine, pw)), encoding="utf-8")
            elif target.exists():
                target.unlink()
            v["hasPassword"] = bool(pw)
        (SECURE / "state.enc").write_text(json.dumps(secure.lock({"crews": views, "updated": now().strftime("%Y-%m-%d %H:%M")}, admin)), encoding="utf-8")
        for f in SECURE.glob("*.enc"):   # 명단에서 빠진 크루의 잠금 파일 정리
            if f.stem not in views and f.stem not in ("store", "state"):
                f.unlink()
        team.update(rate=round(rate_n / rate_g * 100) if rate_g else None, donated=donated)
    out["team"] = team
    out["updated"] = now().strftime("%Y-%m-%d %H:%M")
    DATA.write_text(HEAD + json.dumps(out, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8", newline="\n")
    if failed:
        sys.exit("실패: " + ", ".join(failed))


if __name__ == "__main__":
    main(set(sys.argv[1:]) or None)
