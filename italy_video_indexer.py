import base64
import csv
import io
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types
from PIL import Image

# ================= 設定區 =================
VIDEO_DIR = r"\\192.168.1.113\homes\bbslite\義大利"
EXCLUDE_FOLDERS = {"畢業典禮"}           # 排除不掃描的資料夾
YT_JSONL_PATH = "yt_playlists.jsonl"     # 步驟 2 匯出的 YouTube 清單檔
CACHE_FILE = "index_cache.json"          # 斷點續傳快取
OUTPUT_CSV = "italy_videos.csv"          # 輸出的 CSV 總表
OUTPUT_HTML = "italy_catalog.html"       # 輸出的互動式網頁目錄
MODEL_NAME = "gemini-3.5-flash-lite"
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts"}
ITALY_TZ = ZoneInfo("Europe/Rome")
# ==========================================

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY


def normalize_name(name: str) -> str:
    """移除副檔名、空白與符號，用於寬容比對檔名與 YouTube 標題"""
    stem = Path(name).stem.lower()
    return re.sub(r"[\W_]+", "", stem)


def extract_clip_id(text: str) -> str:
    """精準萃取相機流水號（例如 00_002、10_075），避開日期時間交界處"""
    m = re.search(r"(?<!\d)(\d{2}_\d{3})(?!\d)", text)
    return m.group(1) if m else ""


def load_youtube_data(jsonl_path: str) -> list[dict]:
    items = []
    if not os.path.exists(jsonl_path):
        print(f"⚠️ 找不到 {jsonl_path}，將先產出不含 YouTube 連結的清單。")
        return items
    with open(jsonl_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                vid = data.get("id")
                url = data.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else "")
                if url and not url.startswith("http"):
                    url = f"https://www.youtube.com/watch?v={url}"
                items.append({
                    "title": data.get("title", ""),
                    "norm_title": normalize_name(data.get("title", "")),
                    "duration": float(data.get("duration") or 0),
                    "url": url,
                    "playlist": data.get("playlist_title", ""),
                })
            except json.JSONDecodeError:
                continue
    return items


def match_youtube(file_path: Path, duration: float, yt_items: list[dict]) -> dict:
    """雙因子精準配對：優先比對相機流水號 (00_002) + 片長驗證"""
    local_id = extract_clip_id(file_path.name)

    # 1. 最高精準度：流水號相同 + 片長誤差在 3 秒內
    if local_id:
        for item in yt_items:
            if extract_clip_id(item["title"]) == local_id and (
                item["duration"] == 0 or abs(item["duration"] - duration) <= 3.0
            ):
                return item
        # 2. 次選：流水號完全相同
        for item in yt_items:
            if extract_clip_id(item["title"]) == local_id:
                return item

    # 3. 備援：正規化檔名比對
    norm_local = normalize_name(file_path.name)
    for item in yt_items:
        if item["norm_title"] == norm_local and (
            item["duration"] == 0 or abs(item["duration"] - duration) <= 2.5
        ):
            return item

    return {"url": "", "title": "", "playlist": ""}


def extract_metadata(video_path: Path) -> dict:
    """用 ffprobe 萃取拍攝時間（轉義大利時區）、片長與 GPS"""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(video_path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    meta = {"date": "", "datetime_str": "", "duration": 0.0, "gps": ""}
    if res.returncode != 0:
        return meta

    data = json.loads(res.stdout)
    fmt = data.get("format", {})
    tags = fmt.get("tags", {})
    meta["duration"] = float(fmt.get("duration") or 0.0)

    raw_time = tags.get("creation_time") or tags.get("com.apple.quicktime.creationdate")
    if raw_time:
        try:
            dt = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            dt_italy = dt.astimezone(ITALY_TZ)
            meta["date"] = dt_italy.strftime("%Y-%m-%d")
            meta["datetime_str"] = dt_italy.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    if not meta["date"]:
        dt = datetime.fromtimestamp(video_path.stat().st_mtime, tz=ITALY_TZ)
        meta["date"] = dt.strftime("%Y-%m-%d")
        meta["datetime_str"] = dt.strftime("%Y-%m-%d %H:%M") + " (檔時)"

    gps = tags.get("com.apple.quicktime.location.ISO6709") or tags.get("location") or ""
    meta["gps"] = gps.strip("/")
    return meta


def extract_contact_sheet_and_thumb(video_path: Path, duration: float) -> tuple[bytes | None, str]:
    """抽取 4 個時間點拼成 2x2 聯絡表給 AI，並回傳一張微型 base64 縮圖供 HTML 顯示"""
    ratios = [0.15, 0.40, 0.65, 0.85]
    frames = []
    for r in ratios:
        ts = max(0.2, duration * r) if duration > 1 else 0.0
        cmd = [
            "ffmpeg", "-ss", f"{ts:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale=480:-1",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "5", "-"
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode == 0 and res.stdout:
            try:
                frames.append(Image.open(io.BytesIO(res.stdout)).convert("RGB"))
            except Exception:
                continue

    if not frames:
        return None, ""

    while len(frames) < 4:
        frames.append(frames[-1])

    w, h = frames[0].size
    grid = Image.new("RGB", (w * 2, h * 2))
    positions = [(0, 0), (w, 0), (0, h), (w, h)]
    for img, pos in zip(frames[:4], positions):
        grid.paste(img.resize((w, h)), pos)

    buf_grid = io.BytesIO()
    grid.save(buf_grid, format="JPEG", quality=80)

    thumb_img = frames[1].copy()
    thumb_img.thumbnail((320, 320))
    buf_thumb = io.BytesIO()
    thumb_img.save(buf_thumb, format="JPEG", quality=65)
    thumb_b64 = base64.b64encode(buf_thumb.getvalue()).decode("ascii")

    return buf_grid.getvalue(), f"data:image/jpeg;base64,{thumb_b64}"


def analyze_with_gemini(grid_bytes: bytes, meta: dict, filename: str, location_hint: str) -> dict:
    """呼叫 Gemini 產出結構化繁體中文摘要"""
    prompt = f"""
這是一支歐洲旅遊影片中，依時間順序抽取的 2x2 關鍵畫面。
已知資訊：
- 所屬播放清單或資料夾（極高機率的拍攝地點）：{location_hint}
- 原始檔名：{filename}
- 當地拍攝時間：{meta['datetime_str']}
- GPS 座標：{meta['gps'] or '無'}

請根據畫面內容、地點提示與 GPS（若有），以繁體中文回傳嚴格的 JSON 格式（不要有 Markdown 標記）：
{{
  "city": "城市或地點名稱（優先參考地點提示，例如：米蘭、威尼斯、羅馬、弗羅倫斯、比薩、瑞士）",
  "summary": "15字以內的一句話精準標題摘要（例如：聖馬可廣場與搭貢多拉）",
  "description": "40~60字的簡易說明，描述畫面中的景點、人物活動、天氣或食物亮點",
  "tags": ["標籤1", "標籤2", "標籤3"]
}}
"""
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=grid_bytes, mime_type="image/jpeg"),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    data = json.loads(response.text)
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    if isinstance(data, dict):
        return data
    return {}


def generate_html(records: list[dict], output_path: str):
    """產出零相依、離線可用的互動式影音導覽網頁"""
    data_json = json.dumps(records, ensure_ascii=False)
    html_content = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>義大利旅遊影片導覽目錄</title>
<style>
  :root {{ --bg: #f6f4fb; --card: #ffffff; --text: #1e1b2e; --muted: #645d78; --accent: #6c4fd6; --border: #e4dff2; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg: #0f172a; --card: #1e293b; --text: #f1f5f9; --muted: #94a3b8; --accent: #8b5cf6; --border: #334155; }}
  }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 20px; }}
  .container {{ max-width: 1180px; margin: 0 auto; }}
  h1 {{ margin: 0 0 16px; font-size: 1.6rem; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 20px; background: var(--card); padding: 14px; border-radius: 12px; border: 1px solid var(--border); }}
  input, select {{ padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font-size: 0.95rem; }}
  input {{ flex: 1; min-width: 220px; }}
  .stats {{ width: 100%; font-size: 0.85rem; color: var(--muted); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; transition: transform 0.15s; }}
  .card:hover {{ transform: translateY(-2px); }}
  .thumb {{ width: 100%; height: 170px; object-fit: cover; background: #000; }}
  .body {{ padding: 14px; flex: 1; display: flex; flex-direction: column; gap: 6px; }}
  .meta {{ font-size: 0.8rem; color: var(--muted); display: flex; justify-content: space-between; }}
  .title {{ font-weight: 700; font-size: 1.05rem; line-height: 1.35; }}
  .desc {{ font-size: 0.9rem; color: var(--muted); line-height: 1.5; flex: 1; }}
  .tags {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }}
  .tag {{ font-size: 0.75rem; background: var(--bg); border: 1px solid var(--border); padding: 2px 8px; border-radius: 999px; }}
  .btn {{ display: block; text-align: center; margin-top: 10px; padding: 9px; border-radius: 8px; background: var(--accent); color: #fff; text-decoration: none; font-weight: 600; font-size: 0.9rem; }}
  .btn.disabled {{ background: var(--border); color: var(--muted); pointer-events: none; }}
</style>
</head>
<body>
<div class="container">
  <h1>🇮🇹 義大利旅遊影片索引目錄</h1>
  <div class="controls">
    <input id="q" type="search" placeholder="搜尋景點、美食、活動、檔名或標籤...">
    <select id="city"><option value="">全部城市</option></select>
    <select id="date"><option value="">全部日期</option></select>
    <div class="stats" id="stats"></div>
  </div>
  <div class="grid" id="grid"></div>
</div>
<script>
const DATA = {data_json};
const qEl = document.getElementById('q');
const cityEl = document.getElementById('city');
const dateEl = document.getElementById('date');
const gridEl = document.getElementById('grid');
const statsEl = document.getElementById('stats');

[...new Set(DATA.map(d => d.city).filter(Boolean))].sort().forEach(c => {{
  cityEl.innerHTML += `<option value="${{c}}">${{c}}</option>`;
}});
[...new Set(DATA.map(d => d.date).filter(Boolean))].sort().forEach(d => {{
  dateEl.innerHTML += `<option value="${{d}}">${{d}}</option>`;
}});

function fmtDur(sec) {{
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${{m}}:${{String(s).padStart(2, '0')}}`;
}}

function render() {{
  const q = qEl.value.trim().toLowerCase();
  const c = cityEl.value;
  const d = dateEl.value;
  const filtered = DATA.filter(item => {{
    if (c && item.city !== c) return false;
    if (d && item.date !== d) return false;
    if (q) {{
      const hay = `${{item.summary}} ${{item.description}} ${{item.city}} ${{item.filename}} ${{(item.tags||[]).join(' ')}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
  statsEl.textContent = `顯示 ${{filtered.length}} / ${{DATA.length}} 支影片`;
  gridEl.innerHTML = filtered.map(item => `
    <div class="card">
      ${{item.thumb ? `<img class="thumb" src="${{item.thumb}}" loading="lazy">` : ''}}
      <div class="body">
        <div class="meta"><span>📅 ${{item.datetime_str}} · 📍 ${{item.city}}</span><span>⏱ ${{fmtDur(item.duration)}}</span></div>
        <div class="title">${{item.summary}}</div>
        <div class="desc">${{item.description}}</div>
        <div class="tags">${{(item.tags || []).map(t => `<span class="tag">#${{t}}</span>`).join('')}}</div>
        ${{item.youtube_url
          ? `<a class="btn" href="${{item.youtube_url}}" target="_blank" rel="noopener">▶ 在 YouTube 觀看</a>`
          : `<span class="btn disabled">尚未配對到 YouTube 連結 (${{item.filename}})</span>`}}
      </div>
    </div>
  `).join('');
}}
[qEl, cityEl, dateEl].forEach(el => el.addEventListener('input', render));
render();
</script>
</body>
</html>"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


def main():
    yt_items = load_youtube_data(YT_JSONL_PATH)
    cache = json.loads(Path(CACHE_FILE).read_text(encoding="utf-8")) if Path(CACHE_FILE).exists() else {}

    video_files = sorted(
        p for p in Path(VIDEO_DIR).rglob("*")
        if p.is_file()
        and p.suffix.lower() in VIDEO_EXTS
        and not any(ex in p.parts for ex in EXCLUDE_FOLDERS)
    )
    print(f"找到 {len(video_files)} 支影片，開始建立索引...")

    records = []
    for idx, vf in enumerate(video_files, 1):
        key = str(vf.relative_to(VIDEO_DIR))
        meta = extract_metadata(vf)
        yt = match_youtube(vf, meta["duration"], yt_items)

        if key in cache:
            rec = dict(cache[key])
        else:
            print(f"[{idx}/{len(video_files)}] 分析中：{vf.name}")
            grid_bytes, thumb_b64 = extract_contact_sheet_and_thumb(vf, meta["duration"])
            if not grid_bytes:
                print(f"  ⚠️ 略過（無法抽幀）：{vf.name}")
                continue

            rel_parts = vf.relative_to(VIDEO_DIR).parts
            nas_folder = rel_parts[0] if len(rel_parts) > 1 else "義大利"
            location_hint = yt["playlist"] if yt["playlist"] else nas_folder

            try:
                ai = analyze_with_gemini(grid_bytes, meta, vf.name, location_hint)
            except Exception as e:
                print(f"  ❌ API 錯誤：{e}")
                continue

            rec = {
                "filename": vf.name,
                "date": meta["date"],
                "datetime_str": meta["datetime_str"],
                "duration": round(meta["duration"], 1),
                "gps": meta["gps"],
                "city": ai.get("city", location_hint),
                "summary": ai.get("summary", vf.name),
                "description": ai.get("description", ""),
                "tags": ai.get("tags", []),
                "thumb": thumb_b64,
            }
            cache[key] = rec
            Path(CACHE_FILE).write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

        rec["youtube_url"] = yt["url"]
        rec["playlist"] = yt["playlist"]

        # 1. 若有配對到 YouTube 清單（如 "20260527弗羅倫斯"），自動校正真實日期與城市
        if yt["playlist"]:
            m = re.match(r"(\d{4})(\d{2})(\d{2})(.+)", yt["playlist"])
            if m:
                real_date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                real_city = m.group(4).strip()
                rec["city"] = real_city
                if rec["date"].startswith("2023"):
                    rec["date"] = real_date
                    time_part = rec["datetime_str"].split(" ")[1] if " " in rec["datetime_str"] else ""
                    rec["datetime_str"] = f"{real_date} {time_part}".strip()

        records.append(rec)

    # 2. 用已校正影片的「相機流水號」推算未配對影片的真實日期與城市
    def get_seq_num(fname: str) -> int | None:
        cid = extract_clip_id(fname)
        return int(cid.split("_")[1]) if cid else None

    anchors = []
    for r in records:
        seq = get_seq_num(r["filename"])
        if seq is not None and not r["date"].startswith("2023"):
            anchors.append((seq, r["date"], r["city"]))

    fixed_count = 0
    for r in records:
        if r["date"].startswith("2023") and anchors:
            seq = get_seq_num(r["filename"])
            if seq is not None:
                nearest = min(anchors, key=lambda a: abs(a[0] - seq))
                _, real_date, real_city = nearest
                r["date"] = real_date
                r["city"] = real_city
                time_part = r["datetime_str"].split(" ")[1] if " " in r["datetime_str"] else ""
                r["datetime_str"] = f"{real_date} {time_part} (推算)".strip()
                fixed_count += 1

    if fixed_count:
        print(f"🔧 已透過相鄰流水號，自動校正 {fixed_count} 支未配對影片的日期與城市")

    records.sort(key=lambda x: x["datetime_str"])

    with open(OUTPUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["日期時間", "城市", "一句話摘要", "簡易說明", "標籤", "片長(秒)", "YouTube 連結", "原始檔名"])
        for r in records:
            writer.writerow([
                r["datetime_str"], r["city"], r["summary"], r["description"],
                ", ".join(r["tags"]), r["duration"], r["youtube_url"], r["filename"]
            ])

    generate_html(records, OUTPUT_HTML)
    matched = sum(1 for r in records if r["youtube_url"])
    print(f"\n✅ 完成！共整理 {len(records)} 支影片（成功配對 YouTube 連結：{matched} 支）")
    print(f"📄 表格檔：{OUTPUT_CSV}")
    print(f"🌐 互動目錄：{OUTPUT_HTML}（直接用瀏覽器雙擊開啟）")


if __name__ == "__main__":
    main()