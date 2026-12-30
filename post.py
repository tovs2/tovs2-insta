"""매일 0시(KST)에 queue/, 아침 8시에 queue-0800/, 저녁 8시에 queue-2000/ 의 YYYY-MM-DD/ 폴더의 게시물을 인스타에 올린다.
폴더 안: 사진(.jpg 여러 장이면 카드 묶음, 파일 이름 순서) 또는 영상(.mp4 1개 = 릴스) + caption.txt
"""
import os, sys, time, json, datetime, pathlib, urllib.parse, urllib.request

TOKEN = os.environ["IG_TOKEN"].strip()
# 인스타 로그인 토큰(IGAA…)은 graph.instagram.com, 페이스북(통합) 로그인 토큰은 graph.facebook.com
HOST = "graph.instagram.com" if TOKEN.startswith("IG") else "graph.facebook.com"
API = f"https://{HOST}/" + os.environ.get("IG_API_VERSION", "v23.0")
IG_ID = os.environ.get("IG_USER_ID", "17841453072411445")  # @tov_s2
REPO = os.environ["GITHUB_REPOSITORY"]          # 예: tovs2/tovs2-insta
BRANCH = os.environ.get("BRANCH", "main")
DRY = os.environ.get("DRY_RUN") == "1"

def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API 오류 {e.code}: {e.read().decode()}")

def wait_ready(cid, tries=30):
    for _ in range(tries):
        st = call("GET", cid, fields="status_code,status")
        s = st.get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            sys.exit(f"컨테이너 실패: {st}")
        time.sleep(20)
    sys.exit("영상 처리 시간 초과")

def raw(p):
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/" + urllib.parse.quote(p.as_posix())

def check():
    info = call("GET", IG_ID, fields="username,media_count")
    lim = call("GET", f"{IG_ID}/content_publishing_limit", fields="quota_usage,config")
    print("연결 확인:", info.get("username"), "게시물", info.get("media_count"), "| 오늘 사용량", lim)
    for m in call("GET", f"{IG_ID}/media", fields="id,timestamp,media_type,permalink,caption", limit="6").get("data", []):
        print("최근:", m.get("id"), m.get("timestamp"), m.get("media_type"), m.get("permalink"), (m.get("caption") or "")[:30].replace("\n", " "))
    try:
        print("상세:", call("GET", "18117727511175714", fields="id,timestamp,permalink,media_type,is_shared_to_feed,media_product_type"))
    except SystemExit as e:
        print("상세 조회 실패:", e)

def make_reel(ig, post, vid, caption):
    """릴스 컨테이너를 만들고 처리 완료까지 기다린 뒤 id를 돌려준다(게시는 안 함)."""
    extra = {"cover_url": raw(post / "cover.jpg")} if (post / "cover.jpg").exists() else {}
    cid = None
    try:  # 영상 파일을 직접 올리기(재개 가능 업로드)
        r = call("POST", f"{ig}/media", media_type="REELS", upload_type="resumable", caption=caption, share_to_feed="true", **extra)
        data = vid.read_bytes()
        req = urllib.request.Request(r["uri"], data=data, method="POST", headers={
            "Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(data))})
        with urllib.request.urlopen(req, timeout=300) as resp:
            print("영상 업로드:", resp.read().decode()[:200])
        cid = r["id"]
    except SystemExit as e:
        print("직접 업로드 실패, 주소 방식으로 재시도:", e)
    except Exception as e:
        print("직접 업로드 실패, 주소 방식으로 재시도:", repr(e)[:300])
    if not cid:
        cid = call("POST", f"{ig}/media", media_type="REELS", video_url=raw(vid), caption=caption, share_to_feed="true", **extra)["id"]
    wait_ready(cid)
    return cid

def insights():
    """최근 릴스의 인사이트를 읽기만 한다(게시 안 함)."""
    ms = call("GET", f"{IG_ID}/media", fields="id,timestamp,media_product_type,permalink,caption,like_count,comments_count", limit="25").get("data", [])
    metrics = "views,reach,likes,comments,saved,shares,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time"
    for m in ms:
        if m.get("media_product_type") != "REELS":
            continue
        head = f"{m['timestamp'][:16]} {(m.get('caption') or '')[:24].replace(chr(10), ' ')}"
        try:
            r = call_soft("GET", f"{m['id']}/insights", metric=metrics)
            vals = {d["name"]: d["values"][0]["value"] for d in r.get("data", [])}
        except Exception as e:
            vals = {"오류": str(e)[:200]}
        fb = call_soft("GET", f"{m['id']}/insights", metric="reach,views", breakdown="follow_type")
        print("인사이트:", head, "| 좋아요", m.get("like_count"), "댓글", m.get("comments_count"), "|", json.dumps(vals, ensure_ascii=False), "| 팔로워구분:", json.dumps(fb, ensure_ascii=False)[:400])

def call_soft(method, path, **params):
    try:
        return call(method, path, **params)
    except SystemExit as e:
        return {"error": str(e)[:300]}

def main():
    if pathlib.Path("PAUSE").exists() and os.environ.get("CHECK") != "1" and os.environ.get("INSIGHTS") != "1":
        print("일시 정지 중(PAUSE 파일): 게시 안 함"); return
    if os.environ.get("CHECK") == "1":
        check(); return
    if os.environ.get("INSIGHTS") == "1":
        insights(); return
    if os.environ.get("REEL_TEST"):  # 게시하지 않고 릴스가 받아들여지는지만 확인
        post = pathlib.Path(os.environ["REEL_TEST"])
        vid = sorted(post.glob("*.mp4"))[0]
        cid = make_reel(IG_ID, post, vid, "테스트(게시 안 함)")
        print("릴스 확인 성공(게시 안 함):", call("GET", cid, fields="id,status_code,status")); return
    day = os.environ.get("POST_DATE") or (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).date().isoformat()
    folder = pathlib.Path(os.environ.get("QUEUE") or "queue") / day
    if not folder.is_dir():
        print(f"{day}: 올릴 게시물 없음"); return
    ig = IG_ID
    recent = [m.get("caption", "")[:40] for m in call("GET", f"{ig}/media", fields="caption", limit="15").get("data", [])]
    for post in sorted([folder] + [p for p in folder.iterdir() if p.is_dir()]):
        files = sorted(post.iterdir())
        caption = (post / "caption.txt").read_text(encoding="utf-8") if (post / "caption.txt").exists() else ""
        imgs = [f for f in files if f.suffix.lower() in (".jpg", ".jpeg")]
        vids = [f for f in files if f.suffix.lower() == ".mp4"]
        if not imgs and not vids:
            continue
        print(f"게시 준비: {post} 사진 {len(imgs)} 영상 {len(vids)}")
        if DRY:
            continue
        if caption and caption[:40] in recent:
            print("이미 올라간 게시물이라 건너뜀"); continue
        if vids:
            cid = make_reel(ig, post, vids[0], caption)
        elif len(imgs) == 1:
            cid = call("POST", f"{ig}/media", image_url=raw(imgs[0]), caption=caption)["id"]
            wait_ready(cid)
        else:
            kids = []
            for f in imgs[:10]:
                k = call("POST", f"{ig}/media", image_url=raw(f), is_carousel_item="true")["id"]
                wait_ready(k); kids.append(k)
            cid = call("POST", f"{ig}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
            wait_ready(cid)
        res = call("POST", f"{ig}/media_publish", creation_id=cid)
        print(f"게시 완료: {res}")

if __name__ == "__main__":
    main()
