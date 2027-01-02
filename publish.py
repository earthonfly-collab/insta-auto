# publish.py — 폴더 안의 사진(1~10장)과 caption.txt를 인스타에 올립니다
import os, sys, glob, time, urllib.parse, requests

API = "https://graph.facebook.com/v26.0"
USER = os.environ["IG_USER_ID"]
TOKEN = os.environ["IG_ACCESS_TOKEN"]
BASE = os.environ["IMG_BASE"].rstrip("/")
folder = sys.argv[1].strip("/")

# threads.txt가 있는 폴더는 스레드로 올립니다
if os.path.exists(f"{folder}/threads.txt"):
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "publish_threads.py"), run_name="__main__")
    sys.exit(0)


def call(path, **data):
    data["access_token"] = TOKEN
    r = requests.post(f"{API}/{path}", data=data, timeout=60).json()
    if "error" in r:
        e = r["error"]
        sys.exit(f"오류(#{e.get('code')}): {e.get('message')}")
    return r["id"]


if os.path.exists(f"{folder}/posted.txt"):
    sys.exit(f"{folder}는 이미 올린 폴더예요. 다시 올리려면 posted.txt를 지우세요")

# 영상을 Meta 서버로 직접 보내고 처리가 끝날 때까지 기다립니다 (스토리 영상용)
def send_video(video, **data):
    box = call(f"{USER}/media", upload_type="resumable", **data)
    with open(video, "rb") as fh:
        up = requests.post(f"https://rupload.facebook.com/ig-api-upload/v26.0/{box}",
                           headers={"Authorization": f"OAuth {TOKEN}", "offset": "0",
                                    "file_size": str(os.path.getsize(video))},
                           data=fh, timeout=600).json()
    if not up.get("success"):
        sys.exit(f"오류: 영상 전송 실패 — {up}")
    state = {}
    for _ in range(100):
        time.sleep(6)
        state = requests.get(f"{API}/{box}", params={"fields": "status_code,status", "access_token": TOKEN}, timeout=30).json()
        if state.get("status_code") in ("FINISHED", "ERROR"):
            break
    if state.get("status_code") != "FINISHED":
        sys.exit(f"오류: 영상 처리 실패 — {state.get('status') or state}")
    return box


# story.txt가 있는 폴더는 사진이나 영상(mp4)을 한 개씩 스토리로 올립니다 (캡션 없음)
if os.path.exists(f"{folder}/story.txt"):
    shots = sorted(p for p in glob.glob(f"{folder}/*") if p.lower().endswith((".jpg", ".jpeg", ".mp4")))[:10]
    if not shots:
        sys.exit(f"오류: {folder} 폴더에 JPG 사진이나 MP4 영상이 없어요")
    done_ids = []
    for p in shots:
        if p.lower().endswith(".mp4"):
            box = send_video(p, media_type="STORIES")
            done_ids.append(call(f"{USER}/media_publish", creation_id=box))
            print("스토리 영상 게시:", os.path.basename(p), done_ids[-1])
            continue
        url = BASE + "/" + urllib.parse.quote(p.replace("\\", "/"))
        box = call(f"{USER}/media", image_url=url, media_type="STORIES")
        for _ in range(20):
            state = requests.get(f"{API}/{box}", params={"fields": "status_code", "access_token": TOKEN}, timeout=30).json()
            if state.get("status_code") in ("FINISHED", "ERROR"):
                break
            time.sleep(3)
        if state.get("status_code") == "ERROR":
            sys.exit(f"오류: 스토리 사진 처리 실패 ({os.path.basename(p)})")
        time.sleep(5)
        for attempt in range(6):  # #9007(아직 준비 안 됨)이면 잠시 후 다시 시도
            r = requests.post(f"{API}/{USER}/media_publish", data={"creation_id": box, "access_token": TOKEN}, timeout=60).json()
            if "id" in r:
                break
            e = r.get("error", {})
            if e.get("code") != 9007 or attempt == 5:
                sys.exit(f"오류(#{e.get('code')}): {e.get('message')}")
            time.sleep(10)
        done_ids.append(r["id"])
        print("스토리 게시:", os.path.basename(p), done_ids[-1])
    open(f"{folder}/posted.txt", "w").write(",".join(done_ids))
    print("스토리 게시 완료!", len(done_ids), "개")
    sys.exit(0)

# reel.mp4가 있는 폴더는 릴스로 올립니다 (영상은 Meta 서버로 직접 전송)
if os.path.exists(f"{folder}/reel.mp4"):
    cap_file = f"{folder}/caption.txt"
    caption = open(cap_file, encoding="utf-8").read() if os.path.exists(cap_file) else ""
    data = {"media_type": "REELS", "upload_type": "resumable", "caption": caption, "share_to_feed": "true"}
    if os.path.exists(f"{folder}/cover.jpg"):
        data["cover_url"] = BASE + "/" + urllib.parse.quote(f"{folder}/cover.jpg")
    box = call(f"{USER}/media", **data)
    video = f"{folder}/reel.mp4"
    with open(video, "rb") as fh:
        up = requests.post(f"https://rupload.facebook.com/ig-api-upload/v26.0/{box}",
                           headers={"Authorization": f"OAuth {TOKEN}", "offset": "0",
                                    "file_size": str(os.path.getsize(video))},
                           data=fh, timeout=600).json()
    if not up.get("success"):
        sys.exit(f"오류: 영상 전송 실패 — {up}")
    state = {}
    for _ in range(100):  # 영상 처리는 사진보다 오래 걸려요 (최대 약 10분)
        time.sleep(6)
        state = requests.get(f"{API}/{box}", params={"fields": "status_code,status", "access_token": TOKEN}, timeout=30).json()
        if state.get("status_code") in ("FINISHED", "ERROR"):
            break
    if state.get("status_code") != "FINISHED":
        sys.exit(f"오류: 릴스 영상 처리 실패 — {state.get('status') or state}")
    post_id = call(f"{USER}/media_publish", creation_id=box)
    open(f"{folder}/posted.txt", "w").write(post_id)
    print("릴스 게시 완료! 게시물 번호:", post_id)
    sys.exit(0)

# 영상(mp4)이 들어 있는 폴더는 영상·사진을 섞은 여러 장 게시물로 올립니다 (01.mp4, 02.jpg … 이름 순서, 2~10장)
clips = sorted(p for p in glob.glob(f"{folder}/*") if p.lower().endswith((".mp4", ".jpg", ".jpeg")))
if any(p.lower().endswith(".mp4") for p in clips):
    if not 2 <= len(clips) <= 10:
        sys.exit(f"오류: 영상 카드는 2~10장이어야 해요 (지금 {len(clips)}장)")
    cap_file = f"{folder}/caption.txt"
    caption = open(cap_file, encoding="utf-8").read() if os.path.exists(cap_file) else ""

    def wait_ready(box, name, tries=100):
        state = {}
        for _ in range(tries):
            state = requests.get(f"{API}/{box}", params={"fields": "status_code,status", "access_token": TOKEN}, timeout=30).json()
            if state.get("status_code") == "FINISHED":
                return
            if state.get("status_code") in ("ERROR", "EXPIRED"):
                break
            time.sleep(6)
        sys.exit(f"오류: {name} 처리 실패 — {state.get('status') or state}")

    kids = []
    for p in clips:
        if p.lower().endswith(".mp4"):  # 영상은 릴스처럼 Meta 서버로 직접 전송
            box = call(f"{USER}/media", media_type="VIDEO", upload_type="resumable", is_carousel_item="true")
            with open(p, "rb") as fh:
                up = requests.post(f"https://rupload.facebook.com/ig-api-upload/v26.0/{box}",
                                   headers={"Authorization": f"OAuth {TOKEN}", "offset": "0",
                                            "file_size": str(os.path.getsize(p))},
                                   data=fh, timeout=600).json()
            if not up.get("success"):
                sys.exit(f"오류: {os.path.basename(p)} 전송 실패 — {up}")
        else:
            box = call(f"{USER}/media", image_url=BASE + "/" + urllib.parse.quote(p.replace("\\", "/")), is_carousel_item="true")
        print("전송:", os.path.basename(p), flush=True)
        kids.append(box)
    for p, k in zip(clips, kids):
        wait_ready(k, os.path.basename(p))
    print("카드 처리 완료", flush=True)
    box = call(f"{USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)
    wait_ready(box, "묶음 게시물")
    post_id = call(f"{USER}/media_publish", creation_id=box)
    open(f"{folder}/posted.txt", "w").write(post_id)
    print("영상 카드 게시 완료! 게시물 번호:", post_id)
    sys.exit(0)

photos = sorted(p for p in glob.glob(f"{folder}/*") if p.lower().endswith((".jpg", ".jpeg")))[:10]
if not photos:
    sys.exit(f"{folder} 폴더에 JPG 사진이 없어요")
cap_file = f"{folder}/caption.txt"
caption = open(cap_file, encoding="utf-8").read() if os.path.exists(cap_file) else ""
urls = [BASE + "/" + urllib.parse.quote(p.replace("\\", "/")) for p in photos]

if len(urls) == 1:
    box = call(f"{USER}/media", image_url=urls[0], caption=caption)
else:
    kids = [call(f"{USER}/media", image_url=u, is_carousel_item="true") for u in urls]
    box = call(f"{USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)

# 인스타가 사진을 다 받아 갈 때까지 기다립니다
for _ in range(20):
    state = requests.get(f"{API}/{box}", params={"fields": "status_code", "access_token": TOKEN}, timeout=30).json()
    if state.get("status_code") in ("FINISHED", "ERROR"):
        break
    time.sleep(3)

post_id = call(f"{USER}/media_publish", creation_id=box)
open(f"{folder}/posted.txt", "w").write(post_id)  # 두 번 올라가지 않게 표시
print("게시 완료! 게시물 번호:", post_id)
