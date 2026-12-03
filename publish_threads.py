# publish_threads.py — 폴더 안의 threads.txt(글)와 사진(0~20장)을 스레드에 올립니다
import os, sys, glob, time, urllib.parse, requests

API = "https://graph.threads.net/v1.0"
USER = os.environ.get("THREADS_USER_ID") or "me"
TOKEN = os.environ.get("THREADS_ACCESS_TOKEN", "")
BASE = os.environ["IMG_BASE"].rstrip("/")
folder = sys.argv[1].strip("/")

if not TOKEN:
    sys.exit("오류(스레드): THREADS_ACCESS_TOKEN Secret이 비어 있어요")


def call(path, **data):
    data["access_token"] = TOKEN
    r = requests.post(f"{API}/{path}", data=data, timeout=60).json()
    if "error" in r:
        e = r["error"]
        sys.exit(f"오류(스레드 #{e.get('code')}): {e.get('message')}")
    return r["id"]


def wait(cid):
    for _ in range(40):
        s = requests.get(f"{API}/{cid}", params={"fields": "status,error_message", "access_token": TOKEN}, timeout=30).json()
        if s.get("status") == "FINISHED":
            return
        if s.get("status") in ("ERROR", "EXPIRED"):
            sys.exit(f"오류(스레드): 사진 처리 실패 — {s.get('error_message')}")
        time.sleep(3)
    sys.exit("오류(스레드): 사진 처리 시간이 너무 오래 걸려요")


if os.path.exists(f"{folder}/posted.txt"):
    sys.exit(f"{folder}는 이미 올린 폴더예요")

text = open(f"{folder}/threads.txt", encoding="utf-8").read().strip()
if len(text) > 500:
    sys.exit(f"오류(스레드): 글이 {len(text)}자예요. 500자 이하로 줄여 주세요")

photos = sorted(p for p in glob.glob(f"{folder}/*") if p.lower().endswith((".jpg", ".jpeg")))[:20]
urls = [BASE + "/" + urllib.parse.quote(p.replace("\\", "/")) for p in photos]

if not urls:
    box = call(f"{USER}/threads", media_type="TEXT", text=text)
elif len(urls) == 1:
    box = call(f"{USER}/threads", media_type="IMAGE", image_url=urls[0], text=text)
else:
    kids = [call(f"{USER}/threads", media_type="IMAGE", image_url=u, is_carousel_item="true") for u in urls]
    for k in kids:
        wait(k)
    box = call(f"{USER}/threads", media_type="CAROUSEL", children=",".join(kids), text=text)

wait(box)
post_id = call(f"{USER}/threads_publish", creation_id=box)
open(f"{folder}/posted.txt", "w").write(post_id)
print("스레드 게시 완료! 게시물 번호:", post_id)
