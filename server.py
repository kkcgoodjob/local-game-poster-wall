# -*- coding: utf-8 -*-
"""海报墙本地服务：只服务 127.0.0.1，负责读库、发封面、启动游戏、备份存档。"""
import base64, hashlib, json, os, re, shutil, subprocess, sys, threading, time, urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
MEDIA = BASE / "media"
STATIC = BASE / "static"


def expand_path(value):
    if value in (None, ""):
        return None
    return Path(os.path.expandvars(os.path.expanduser(str(value))))


def load_app_config():
    config_path = expand_path(os.environ.get("NOCTURNE_CONFIG")) or (DATA_DIR / "config.json")
    config = {}
    if config_path.is_file():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            print(f"[config] 读取失败 {config_path}: {exc}")
    return config, config_path


CONFIG, CONFIG_PATH = load_app_config()


def config_value(key, default=None):
    env_key = "NOCTURNE_" + re.sub(r"([A-Z0-9]+)", r"_\1", key).upper().strip("_")
    if os.environ.get(env_key):
        return os.environ[env_key]
    if key in CONFIG:
        return CONFIG[key]
    return default


def path_config(key, default=None):
    return expand_path(config_value(key, default))


def path_list_config(key, env_name, default=None):
    raw = os.environ.get(env_name)
    if raw is None:
        raw = CONFIG.get(key, default or [])
    if isinstance(raw, str):
        raw = [x for x in re.split(r"[;\n]+", raw) if x.strip()]
    return [expand_path(x) for x in (raw or []) if expand_path(x)]


LIB = DATA_DIR / "library.json"
DEMO_LIB = DATA_DIR / "examples" / "demo-library.json"
ENRICH = DATA_DIR / "enrichment.json"
EXTRAS = DATA_DIR / "extras.json"
ARCHIVES = DATA_DIR / "archives.json"
LOCAL_SCAN = DATA_DIR / "local_scan.json"
CUSTOM_MEDIA = DATA_DIR / "custom_media.json"
PINNED = DATA_DIR / "pinned.json"
FAVORITES = DATA_DIR / "favorites.json"
EXE_LINKS = DATA_DIR / "exe_links.json"
PLAY_HISTORY = DATA_DIR / "play_history.json"
MOVE_MANIFEST = DATA_DIR / "move_manifest.json"
SCAN_TOOL = BASE / "tools" / "scan_local_games.py"

DEFAULT_PLAYNITE_DIR = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "Playnite" / "library"
PLAYNITE_DIR = path_config("playniteLibraryDir", DEFAULT_PLAYNITE_DIR)
PLAYNITE_FILES = path_config("playniteFilesDir", PLAYNITE_DIR / "files")
STEAM_USERDATA = path_config("steamUserdataDir")
STEAM_ROOTS = path_list_config("steamRoots", "NOCTURNE_STEAM_ROOTS")
if not STEAM_ROOTS and STEAM_USERDATA:
    STEAM_ROOTS = [STEAM_USERDATA.parent]
PRIMARY_STEAMID = str(config_value("steamId", "") or "")
SCAN_INTERVAL = int(config_value("scanIntervalSeconds", 600) or 600)
GAME_ROOTS = path_list_config("gameRoots", "NOCTURNE_GAME_ROOTS")
SAVE_BACKUP_DIR = path_config("saveBackupDir", DATA_DIR / "save-snapshots")
RECORDS = path_config("saveRecordsFile", DATA_DIR / "save-records.json")
HOST = str(config_value("host", "127.0.0.1") or "127.0.0.1")
PORT = int(config_value("port", 8765) or 8765)

sys.path.insert(0, str(BASE / "tools"))
try:
    import core_saves
except Exception:
    core_saves = None
try:
    import scan_local_games as local_scan
except Exception:
    local_scan = None
try:
    import detect_saves
except Exception:
    detect_saves = None

if core_saves:
    SAVE_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    core_saves.SNAP = str(SAVE_BACKUP_DIR)
    if STEAM_USERDATA:
        core_saves.STEAM_USERDATA = str(STEAM_USERDATA)
        if hasattr(core_saves, "ANCHORS"):
            core_saves.ANCHORS["Steam云存档"] = str(STEAM_USERDATA)

if detect_saves:
    if STEAM_ROOTS:
        detect_saves.STEAM_ROOTS = STEAM_ROOTS
    detect_saves.PRIMARY_STEAMID = PRIMARY_STEAMID

RAW = {}
GAMES = []
BY_ID = {}
CATEGORIES = []
LIB_MTIME = 0.0
SCAN_MTIME = 0.0
ENRICH_MTIME = 0.0
PLAY_MTIME = 0.0
LAST_SCAN = 0.0
PLAY_LOCK = threading.Lock()


def norm(s):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (s or "").lower())


def load_move_map():
    m = _read_json(MOVE_MANIFEST, {}) or {}
    return {str(k).replace("/", "\\").lower().rstrip("\\"): str(v)
            for k, v in (m.get("mapping") or {}).items()}


def apply_move_path(value, moves):
    if not isinstance(value, str) or not value:
        return value
    low = value.replace("/", "\\").lower()
    for src, dst in moves.items():
        if low == src or low.startswith(src + "\\"):
            return dst + value[len(src):]
    return value


def load_records():
    if not RECORDS.is_file():
        return {}
    try:
        rows = json.loads(RECORDS.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for r in rows:
        out.setdefault(norm(r.get("game", "")), []).append(
            {"label": r.get("label", ""), "path": r.get("src", "")}
        )
    return out


def snapshot_count(name):
    if not core_saves:
        return 0
    d = Path(core_saves.SNAP) / core_saves.safe(name)
    if not d.is_dir():
        return 0
    return len([x for x in d.iterdir() if x.is_dir()])


def public(g):
    labels = sorted({s["label"] for s in g.get("_saves", []) if s.get("label")})
    paths = [
        {"label": s.get("label", ""), "path": s.get("path", ""),
         "exists": bool(s.get("path")) and os.path.isdir(s.get("path", "")),
         "source": s.get("source", "record")}
        for s in g.get("_saves", []) if s.get("path")
    ]
    return {
        "id": g["id"], "name": g["name"], "cover": g.get("cover", ""), "hero": g.get("hero", ""),
        "installed": bool(g.get("installed")), "playtime": int(g.get("playtime", 0)),
        "playCount": int(g.get("playCount", 0)), "favorite": bool(g.get("favorite")),
        "localLaunches": int(g.get("localLaunches", 0)),
        "recent": g.get("recent", ""), "added": g.get("added", ""), "source": g.get("source", ""),
        "appId": g.get("appId", ""), "installDir": g.get("installDir", ""), "exe": g.get("exe", ""),
        "categories": g.get("categories", []), "releaseYear": g.get("releaseYear", ""),
        "description": g.get("description", ""), "saves": snapshot_count(g["name"]),
        "saveLabels": labels, "hasSave": bool(g.get("_saves")), "savePaths": paths,
        "developer": g.get("developer", ""), "publisher": g.get("publisher", ""),
        "archivePaths": g.get("archivePaths", []), "archive": bool(g.get("archivePaths")),
        "pinned": bool(g.get("pinned")), "sourceUrl": g.get("sourceUrl", ""),
    }


def _read_json(path, default=None):
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[overlay] {path.name}: {e}")
    return default


def _overlay(g, item):
    """只补空字段，绝不覆盖 Playnite 原始信息。"""
    for key in ("description", "releaseYear", "developer", "publisher", "sourceUrl"):
        if item.get(key) and not g.get(key):
            g[key] = item[key]
    for key in ("cover", "hero"):
        rel = item.get(key) or ""
        if rel and not g.get(key):
            local = rel.startswith("media/") and (BASE / rel).is_file()
            playnite = rel and not rel.startswith("media/")
            if local or playnite:
                g[key] = rel


CUSTOM_IMAGE_TYPES = {
    "image/png": "png", "image/jpeg": "jpg",
    "image/webp": "webp", "image/gif": "gif",
}
MAX_CUSTOM_IMAGE_BYTES = 12 * 1024 * 1024


def load_custom_media():
    return _read_json(CUSTOM_MEDIA, {}) or {}


def load_pinned():
    data = _read_json(PINNED, {}) or {}
    items = data.get("items", []) if isinstance(data, dict) else []
    return {str(x) for x in items}


def save_pinned(pinned):
    tmp = PINNED.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"items": sorted(pinned)}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PINNED)


def load_favorites():
    data = _read_json(FAVORITES, {}) or {}
    items = data.get("items", []) if isinstance(data, dict) else []
    return {str(x) for x in items}


def save_favorites(favorites):
    tmp = FAVORITES.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"items": sorted(favorites)}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, FAVORITES)


def load_exe_links():
    data = _read_json(EXE_LINKS, {}) or {}
    return data.get("items", {}) if isinstance(data, dict) else {}


def save_exe_links(links):
    tmp = EXE_LINKS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"items": links}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, EXE_LINKS)


def parse_ts(value):
    """把 Playnite 的 /Date()/、ISO 和本地时间字符串统一成 epoch 秒。"""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        v = float(value)
        return v / 1000 if v > 10_000_000_000 else v
    s = str(value).strip()
    if not s:
        return 0.0
    m = re.search(r"/Date\((-?\d+)", s)
    if m:
        return int(m.group(1)) / 1000
    try:
        if "T" in s:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        return time.mktime(time.strptime(s[:19], "%Y/%m/%d %H:%M:%S"))
    except Exception:
        return 0.0


def load_play_history():
    data = _read_json(PLAY_HISTORY, {}) or {}
    return data.get("items", {}) if isinstance(data, dict) else {}


def save_play_history(items):
    tmp = PLAY_HISTORY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PLAY_HISTORY)


def record_launch(gid):
    """从海报墙成功启动一次：累计次数并刷新最近启动时间。"""
    now = datetime.now().isoformat(timespec="seconds")
    with PLAY_LOCK:
        items = load_play_history()
        node = items.get(gid) or {"launches": 0, "seconds": 0, "firstAt": now}
        node["launches"] = int(node.get("launches", 0)) + 1
        node["lastAt"] = now
        items[gid] = node
        save_play_history(items)
        return dict(node)


def add_play_seconds(gid, seconds):
    with PLAY_LOCK:
        items = load_play_history()
        node = items.get(gid) or {"launches": 0, "seconds": 0}
        node["seconds"] = int(node.get("seconds", 0)) + int(seconds)
        node["updatedAt"] = datetime.now().isoformat(timespec="seconds")
        items[gid] = node
        save_play_history(items)
        return int(node["seconds"])


def watch_play_process(gid, proc, started_at):
    """本地 exe 退出后补记游玩时长；单次最多记 12 小时，避免挂着进程刷数据。"""
    try:
        proc.wait()
        seconds = min(int(time.time() - started_at), 12 * 3600)
        if seconds < 20:
            return
        add_play_seconds(gid, seconds)
        g = BY_ID.get(gid)
        if g is not None:
            g["playtime"] = int(g.get("playtime") or 0) + seconds
    except Exception as e:
        print(f"[play-history] watch failed: {e}")


def normalize_exe_path(value):
    value = str(value or "").strip().strip('"')
    if not value:
        return None
    p = Path(os.path.abspath(value))
    if p.suffix.lower() != ".exe":
        raise ValueError("只绑定 .exe 主程序")
    if not p.is_file():
        raise ValueError("找不到这个 exe，请重新选择")
    return p


def link_exe(g, exe_path):
    p = normalize_exe_path(exe_path)
    g["exe"] = str(p)
    g["installDir"] = str(p.parent)
    g["installed"] = True
    links = load_exe_links()
    links[g["id"]] = {
        "exe": str(p),
        "installDir": str(p.parent),
        "updated": time.strftime("%F %T"),
    }
    save_exe_links(links)
    return g["exe"], g["installDir"]


def pick_exe_dialog():
    """弹出 Windows 原生文件选择框，返回所选 exe 路径；取消时返回空串。"""
    ps = r'''
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Filter = '可执行文件 (*.exe)|*.exe|所有文件 (*.*)|*.*'
$dialog.RestoreDirectory = $true
$dialog.Title = '选择游戏主程序'
if ($dialog.ShowDialog() -eq 'OK') { $dialog.FileName }
'''
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=120,
        )
        return (result.stdout or "").strip()
    except Exception as e:
        print(f"[pick-exe] dialog failed: {e}")
        return ""


def refresh_game(g):
    """只复查当前游戏的安装目录/解压目录，更新本机安装状态。"""
    install_dir = str(g.get("installDir") or "")
    archive_paths = [str(x) for x in g.get("archivePaths", [])]
    existing_archives = [p for p in archive_paths if os.path.isfile(p)]

    if install_dir and os.path.isdir(install_dir):
        existing_exe = str(g.get("exe") or "")
        exe = local_scan.find_exe(Path(install_dir)) if local_scan else None
        if exe is not None:
            g["exe"] = str(exe)
        elif existing_exe and os.path.isfile(existing_exe):
            g["exe"] = existing_exe
        g["installDir"] = install_dir
        g["installed"] = True
        return True, "目录已复查，状态已更新为已安装"

    if existing_archives:
        g["installed"] = False
        return False, "压缩包仍在，尚未解压"

    if archive_paths:
        parent = os.path.dirname(archive_paths[0])
        if parent and os.path.isdir(parent):
            target = None
            for child in Path(parent).iterdir():
                if not child.is_dir():
                    continue
                if norm(child.name) and (norm(child.name) in norm(g.get("name", "")) or norm(g.get("name", "")) in norm(child.name)):
                    exe = local_scan.find_exe(child) if local_scan else None
                    if exe is not None:
                        target = (child, exe)
                        break
            if target:
                g["installDir"] = str(target[0])
                g["exe"] = str(target[1])
                g["installed"] = True
                return True, "已发现解压目录，状态已更新为已安装"

    g["installed"] = False
    return False, "安装目录不存在，状态已更新为未安装"


def save_custom_image(gid, data_url, field="cover"):
    if field not in ("cover", "hero"):
        raise ValueError("字段只能是 cover 或 hero")
    m = re.match(r"^data:([^;,]+);base64,(.+)$", data_url or "", re.S)
    if not m:
        raise ValueError("图片格式不正确")
    mime = m.group(1).lower()
    ext = CUSTOM_IMAGE_TYPES.get(mime)
    if not ext:
        raise ValueError("只支持 PNG/JPG/WebP/GIF")
    raw = base64.b64decode(m.group(2))
    if not raw:
        raise ValueError("图片为空")
    if len(raw) > MAX_CUSTOM_IMAGE_BYTES:
        raise ValueError("图片超过 12MB")

    folder = "covers" if field == "cover" else "heroes"
    target_dir = MEDIA / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1((gid + mime).encode("utf-8") + raw).hexdigest()[:12]
    rel = f"media/{folder}/custom-{digest}.{ext}"
    full = (BASE / rel).resolve()
    full.relative_to(target_dir.resolve())

    data = load_custom_media()
    old_entry = data.get("items", {}).get(gid, {})
    old_rel = old_entry.get(field)
    if old_rel and old_rel.startswith("media/"):
        try:
            (BASE / old_rel.replace("/", os.sep)).unlink(missing_ok=True)
        except OSError:
            pass
    full.write_bytes(raw)


    items = data.setdefault("items", {})
    entry = items.setdefault(gid, {})
    entry[field] = rel
    entry["updated"] = time.strftime("%F %T")
    entry["mime"] = mime
    tmp = CUSTOM_MEDIA.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, CUSTOM_MEDIA)
    return rel


def _sid(prefix, value):
    return prefix + hashlib.sha1(value.lower().encode("utf-8")).hexdigest()[:12]


def _norm_path(p):
    return str(p or "").replace("/", "\\").lower().rstrip("\\")


def _scan_game(item, today):
    p = str(item.get("path") or "")
    exe = str(item.get("exe") or "")
    return {
        "id": _sid("scan-", p), "name": item.get("name") or Path(p).name,
        "installDir": p, "exe": exe, "installed": True,
        "playtime": 0, "playCount": 0, "favorite": False,
        "recent": "", "added": today, "source": "本地扫描",
        "appId": "", "categories": ["本地扫描"], "releaseYear": "",
        "description": "", "developer": "", "publisher": "",
        "cover": "", "hero": "", "archivePaths": [],
    }


def _scan_archive(item, today):
    paths = [str(x) for x in item.get("archivePaths") or []]
    return {
        "id": _sid("scan-arc-", paths[0] if paths else item.get("name", "")),
        "name": item.get("name") or "未命名压缩包",
        "installDir": "", "exe": "", "installed": False,
        "playtime": 0, "playCount": 0, "favorite": False,
        "recent": "", "added": today, "source": "本地压缩包",
        "appId": "", "categories": ["压缩包"], "releaseYear": "",
        "description": "", "developer": "", "publisher": "",
        "cover": "", "hero": "", "archivePaths": paths,
    }


def merge_local_scan(raw_games):
    """把 Game 根目录的扫描结果合并进 Playnite 库；只补新条目，不覆盖已有元数据。"""
    scan = _read_json(LOCAL_SCAN, {}) or {}
    items = scan.get("items", []) if isinstance(scan, dict) else []
    if not items:
        return
    today = time.strftime("%Y-%m-%d")
    by_id = {g.get("id"): g for g in raw_games}
    by_path = {_norm_path(g.get("installDir")): g for g in raw_games if g.get("installDir")}
    by_name = {}
    for g in raw_games:
        by_name.setdefault(norm(g.get("name", "")), []).append(g)
    by_archive = {}
    for g in raw_games:
        for p in g.get("archivePaths", []):
            by_archive[_norm_path(p)] = g

    for item in items:
        kind = item.get("kind")
        p = str(item.get("path") or "")
        if kind == "game":
            g = by_id.get(item.get("matchedId") or "")
            if g is None:
                g = by_path.get(_norm_path(p))
            if g is None:
                candidates = by_name.get(norm(item.get("name", "")), [])
                if len(candidates) == 1:
                    g = candidates[0]
            if g is not None:
                if p and os.path.isdir(p):
                    g["installDir"] = p
                    g["installed"] = True
                exe = str(item.get("exe") or "")
                if exe and os.path.isfile(exe):
                    g["exe"] = exe
                    g["installed"] = True
                continue
            g = _scan_game(item, today)
            raw_games.append(g)
            by_id[g["id"]] = g
            by_path[_norm_path(g["installDir"])] = g
            by_name.setdefault(norm(g["name"]), []).append(g)
        elif kind == "archive":
            paths = [str(x) for x in item.get("archivePaths") or []]
            if not paths:
                continue
            g = next((by_archive.get(_norm_path(x)) for x in paths if by_archive.get(_norm_path(x))), None)
            if g is None:
                candidates = by_name.get(norm(item.get("name", "")), [])
                if len(candidates) == 1:
                    g = candidates[0]
            if g is not None:
                g.setdefault("archivePaths", [])
                for x in paths:
                    if x not in g["archivePaths"]:
                        g["archivePaths"].append(x)
                continue
            g = _scan_archive(item, today)
            raw_games.append(g)
            by_id[g["id"]] = g
            by_name.setdefault(norm(g["name"]), []).append(g)
            for x in paths:
                by_archive[_norm_path(x)] = g

    # 本地游戏目录被移动/删除后，不要把“已安装”状态留在界面上。
    for g in raw_games:
        if g.get("source") == "Steam" or g.get("archivePaths"):
            continue
        d = g.get("installDir") or ""
        if d and not os.path.isdir(d):
            g["installed"] = False


def run_local_scan(force=False):
    global LAST_SCAN
    if not SCAN_TOOL.is_file():
        return False
    if not force and LAST_SCAN and (time.time() - LAST_SCAN) < SCAN_INTERVAL:
        return False
    try:
        scan_env = os.environ.copy()
        scan_env["NOCTURNE_GAME_ROOTS"] = ";".join(str(p) for p in GAME_ROOTS)
        subprocess.run(
            [sys.executable, str(SCAN_TOOL)],
            cwd=str(BASE), capture_output=True, timeout=300, env=scan_env,
        )
        LAST_SCAN = time.time()
        print("[scan] Game 根目录扫描完成")
        return True
    except Exception as e:
        print(f"[scan] skipped: {e}")
        return False


def load_library():
    global RAW, GAMES, BY_ID, CATEGORIES, LIB_MTIME, SCAN_MTIME, ENRICH_MTIME, PLAY_MTIME
    RAW = {}
    GAMES = []
    BY_ID = {}
    CATEGORIES = []
    if LIB.is_file():
        RAW = json.loads(LIB.read_text(encoding="utf-8"))
    elif DEMO_LIB.is_file() and config_value("demoData", True):
        RAW = json.loads(DEMO_LIB.read_text(encoding="utf-8"))
        print("[library] 未发现真实库，已载入脱敏示例数据。")
    else:
        RAW = {"games": [], "categories": []}
    enrich = (_read_json(ENRICH, {}) or {}).get("items", {})
    ENRICH_MTIME = ENRICH.stat().st_mtime if ENRICH.is_file() else 0.0
    extras = (_read_json(EXTRAS, {}) or {}).get("games", [])
    archives = _read_json(ARCHIVES, {}) or {}
    archives = archives.get("items", archives) if isinstance(archives, dict) else {}
    custom = (_read_json(CUSTOM_MEDIA, {}) or {}).get("items", {})
    pinned = load_pinned()
    favorites = load_favorites()
    exe_links = load_exe_links()
    history = load_play_history()

    def apply_exe_link(game):
        game["favorite"] = game.get("id") in favorites
        link = exe_links.get(game.get("id"), {})
        exe = str(link.get("exe") or "")
        if exe and os.path.isfile(exe):
            game["exe"] = exe
            game["installDir"] = str(link.get("installDir") or os.path.dirname(exe))
            game["installed"] = True

    def decorate(g):
        """补覆盖层/自定义图/置顶/存档路径映射/收藏与 exe 绑定。"""
        _overlay(g, enrich.get(g.get("id"), {}))
        c = custom.get(g.get("id"), {})
        if c.get("cover"):
            g["cover"] = c["cover"]
        if c.get("hero"):
            g["hero"] = c["hero"]
        g["pinned"] = g.get("id") in pinned
        apply_exe_link(g)
        a = archives.get(g.get("id"), {})
        if a.get("paths"):
            g["archivePaths"] = [apply_move_path(x, moves) for x in a["paths"]]
            if a.get("note"):
                g["archiveNote"] = a["note"]

    raw_games = RAW.get("games", [])
    moves = load_move_map()
    for g in raw_games:
        for key in ("installDir", "exe", "workingDir"):
            if g.get(key):
                g[key] = apply_move_path(g[key], moves)
        if g.get("archivePaths"):
            g["archivePaths"] = [apply_move_path(x, moves) for x in g["archivePaths"]]
        decorate(g)

    # 追加没有被 Playnite 收录的压缩包条目；按 id 和名称双重去重。
    existing_ids = {g.get("id") for g in raw_games}
    existing_names = {norm(g.get("name", "")) for g in raw_games}
    for e in extras:
        if e.get("id") in existing_ids or norm(e.get("name", "")) in existing_names:
            continue
        decorate(e)
        raw_games.append(e)

    known_ids = {g.get("id") for g in raw_games}
    merge_local_scan(raw_games)
    # 扫描新增的条目也要吃到元数据/封面覆盖层。
    for g in raw_games:
        if g.get("id") not in known_ids:
            decorate(g)
    rec = load_records()
    detected = {}
    if detect_saves:
        try:
            detected = detect_saves.load_cache()
        except Exception as e:
            print(f"[saves] cache load failed: {e}")
    for g in raw_games:
        node_play = history.get(str(g.get("id"))) or {}
        launches = int(node_play.get("launches", 0))
        seconds = int(node_play.get("seconds", 0))
        if launches:
            g["localLaunches"] = launches
            g["playCount"] = int(g.get("playCount") or 0) + launches
        if seconds:
            g["playtime"] = int(g.get("playtime") or 0) + seconds
        last_at = node_play.get("lastAt")
        if last_at and parse_ts(last_at) > parse_ts(g.get("recent")):
            g["recent"] = last_at

        key = norm(g.get("name", ""))
        saves = [{"label": s.get("label", ""), "path": s.get("path", ""), "source": "record"} for s in rec.get(key, [])]
        if not saves and key:
            for k, v in rec.items():
                if len(k) >= 4 and len(key) >= 4 and (k in key or key in k):
                    saves = [{"label": s.get("label", ""), "path": s.get("path", ""), "source": "record"} for s in v]
                    break
        if g.get("appId"):
            p = STEAM_USERDATA / PRIMARY_STEAMID / str(g["appId"]) / "remote"
            if p.is_dir() and any(p.iterdir()):
                saves.append({"label": "Steam云存档", "path": str(p), "source": "steam-userdata"})
        node = detected.get(str(g.get("id"))) or {}
        if node.get("saves"):
            for s in node["saves"]:
                s = {**s, "source": s.get("source", "auto")}
                if not any(os.path.normcase(x.get("path", "")) == os.path.normcase(s["path"]) for x in saves):
                    saves.append(s)
        g["_saves"] = saves
        GAMES.append(g)
        BY_ID[g["id"]] = g
    RAW["games"] = raw_games
    RAW["total"] = len(GAMES)
    RAW["installed"] = sum(1 for g in GAMES if g.get("installed"))
    CATEGORIES = sorted({c for g in GAMES for c in g.get("categories", [])})
    LIB_MTIME = LIB.stat().st_mtime if LIB.is_file() else 0.0
    SCAN_MTIME = LOCAL_SCAN.stat().st_mtime if LOCAL_SCAN.is_file() else 0
    PLAY_MTIME = PLAY_HISTORY.stat().st_mtime if PLAY_HISTORY.is_file() else 0
    print(f"[library] {len(GAMES)} games / {RAW['installed']} installed / {len(CATEGORIES)} categories / {len(enrich)} enriched")


def maybe_reload_library():
    """数据文件、覆盖层或 Game 扫描结果变化后，下一次请求自动重载。"""
    global LIB_MTIME, SCAN_MTIME, ENRICH_MTIME, PLAY_MTIME
    try:
        lib_mtime = LIB.stat().st_mtime
    except OSError:
        return False
    scan_mtime = LOCAL_SCAN.stat().st_mtime if LOCAL_SCAN.is_file() else 0
    enrich_mtime = ENRICH.stat().st_mtime if ENRICH.is_file() else 0.0
    play_mtime = PLAY_HISTORY.stat().st_mtime if PLAY_HISTORY.is_file() else 0.0
    if lib_mtime == LIB_MTIME and scan_mtime == SCAN_MTIME and enrich_mtime == ENRICH_MTIME and play_mtime == PLAY_MTIME:
        return False
    try:
        load_library()
        print("[library] auto-reloaded after data files changed")
        return True
    except Exception as e:
        print(f"[library] auto-reload skipped: {e}")
        return False


def game_or_none(gid):
    return BY_ID.get(gid)


def maybe_scan():
    if not LAST_SCAN or (time.time() - LAST_SCAN) >= SCAN_INTERVAL:
        return run_local_scan(force=True)
    return False


def launch_game(g):
    if g.get("archivePaths") and not g.get("installed"):
        return False, "这是压缩包，需要先解压再启动", None
    if not g.get("installed"):
        return False, "这个游戏当前未安装", None
    appid = str(g.get("appId") or "")
    if appid:
        os.startfile(f"steam://rungameid/{appid}")
        return True, "已交给 Steam 启动", None
    exe = g.get("exe") or ""
    if exe and os.path.isfile(exe):
        cwd = g.get("installDir") or os.path.dirname(exe)
        args = g.get("args") or ""
        cmd = [exe] + (args.split() if args else [])
        proc = subprocess.Popen(cmd, cwd=cwd if os.path.isdir(cwd) else None, close_fds=True)
        return True, "已启动", proc
    return False, "没有找到可执行文件，请到 Playnite 里检查启动动作", None


class Handler(BaseHTTPRequestHandler):
    server_version = "NocturneWall/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body=b"", ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return {}

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self.file(STATIC / "index.html", "text/html; charset=utf-8")
        if path.startswith("/static/"):
            p = STATIC / path[len("/static/"):]
            return self.file(p)
        if path == "/api/library":
            maybe_scan()
            maybe_reload_library()
            data = dict(RAW)
            data["games"] = [public(g) for g in GAMES]
            data["categories"] = CATEGORIES
            return self._json(200, data)
        if path == "/api/scan":
            ok = run_local_scan(force=True)
            if ok:
                load_library()
            return self._json(200, {"ok": ok, "games": len(GAMES), "installed": sum(1 for g in GAMES if g.get("installed"))})
        if path == "/api/health":
            return self._json(200, {"ok": True, "games": len(GAMES), "time": time.strftime("%F %T")})
        if path in ("/media/cover", "/media/hero"):
            gid = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("id", [""])[0]
            g = game_or_none(gid)
            if not g:
                return self._send(404, b"not found", "text/plain")
            rel = g.get("cover" if path.endswith("cover") else "hero") or ""
            return self.media(rel)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        body = self._body()
        if path == "/api/reload":
            load_library()
            return self._json(200, {"ok": True, "games": len(GAMES), "installed": sum(1 for g in GAMES if g.get("installed"))})
        if path == "/api/scan":
            ok = run_local_scan(force=True)
            if ok:
                load_library()
            return self._json(200, {"ok": ok, "games": len(GAMES), "installed": sum(1 for g in GAMES if g.get("installed"))})
        gid = body.get("id", "")
        if not gid:
            gid = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("id", [""])[0]
        g = game_or_none(gid)
        if not g:
            return self._json(404, {"ok": False, "message": "找不到这个游戏"})
        try:
            if path == "/api/custom-cover":
                field = body.get("field", "cover")
                rel = save_custom_image(gid, body.get("dataUrl", ""), field)
                g[field] = rel
                return self._json(200, {"ok": True, "message": "海报已替换", "cover": g.get("cover", ""), "hero": g.get("hero", "")})
            if path == "/api/pin":
                pinned = load_pinned()
                want = bool(body.get("pinned", True))
                if want:
                    pinned.add(gid)
                else:
                    pinned.discard(gid)
                save_pinned(pinned)
                g["pinned"] = want
                return self._json(200, {"ok": True, "pinned": want, "message": "已置顶" if want else "已取消置顶"})
            if path == "/api/favorite":
                favorites = load_favorites()
                want = bool(body.get("favorite", not g.get("favorite")))
                if want:
                    favorites.add(gid)
                else:
                    favorites.discard(gid)
                save_favorites(favorites)
                g["favorite"] = want
                return self._json(200, {"ok": True, "favorite": want, "message": "已收藏" if want else "已取消收藏"})
            if path == "/api/pick-exe":
                path = pick_exe_dialog()
                if not path:
                    return self._json(200, {"ok": False, "message": "未选择主程序"})
                return self._json(200, {"ok": True, "exe": path})
            if path == "/api/link-exe":
                exe_path = str(body.get("exePath") or body.get("exe") or "")
                try:
                    exe, install_dir = link_exe(g, exe_path)
                except ValueError as e:
                    return self._json(400, {"ok": False, "message": str(e)})
                return self._json(200, {"ok": True, "message": "已绑定主程序", "installed": True, "installDir": install_dir, "exe": exe})
            if path == "/api/refresh-game":
                ok, msg = refresh_game(g)
                return self._json(200, {"ok": ok, "message": msg, "installed": bool(g.get("installed")), "installDir": g.get("installDir", ""), "exe": g.get("exe", "")})
            if path == "/api/saves":
                force = bool(body.get("force"))
                items = []
                if detect_saves:
                    try:
                        items, cached = detect_saves.detect_cached(g, force=force)
                    except Exception as e:
                        return self._json(500, {"ok": False, "message": f"识别失败：{e}"})
                existing = [s for s in g.get("_saves", []) if s.get("path") and s.get("source") == "record"]
                merged, seen = [], set()
                for s in list(items) + existing:
                    k = os.path.normcase(str(s.get("path", "")))
                    if not k or k in seen or not os.path.isdir(s.get("path", "")):
                        continue
                    seen.add(k)
                    merged.append({"label": s.get("label") or "存档", "path": s["path"],
                                   "source": s.get("source", "auto"), "exists": True})
                g["_saves"] = merged
                return self._json(200, {"ok": True, "savePaths": merged, "detected": len(items)})
            if path == "/api/open-save":
                target = str(body.get("path") or "")
                if target and os.path.isdir(target):
                    os.startfile(target)
                    return self._json(200, {"ok": True, "message": f"已打开 {target}"})
                for s in g.get("_saves", []):
                    if s.get("path") and os.path.isdir(s["path"]):
                        os.startfile(s["path"])
                        return self._json(200, {"ok": True, "message": f"已打开 {s['path']}"})
                return self._json(400, {"ok": False, "message": "还没找到这个游戏的存档目录"})
            if path == "/api/launch":
                ok, msg, proc = launch_game(g)
                game_json = None
                if ok:
                    node = record_launch(g["id"])
                    g["localLaunches"] = int(node.get("launches", 0))
                    g["playCount"] = int(g.get("playCount") or 0) + 1
                    last_at = node.get("lastAt")
                    if last_at and parse_ts(last_at) > parse_ts(g.get("recent")):
                        g["recent"] = last_at
                    if proc is not None:
                        threading.Thread(
                            target=watch_play_process,
                            args=(g["id"], proc, time.time()),
                            daemon=True,
                        ).start()
                    game_json = public(g)
                return self._json(200 if ok else 400, {"ok": ok, "message": msg, "game": game_json})
            if path == "/api/open-folder":
                d = g.get("installDir") or ""
                if d and os.path.isdir(d):
                    os.startfile(d)
                    return self._json(200, {"ok": True, "message": "已打开安装目录"})
                if g.get("archivePaths"):
                    d = os.path.dirname(g["archivePaths"][0])
                    if os.path.isdir(d):
                        os.startfile(d)
                        return self._json(200, {"ok": True, "message": "已打开压缩包所在目录"})
                return self._json(400, {"ok": False, "message": "没有安装目录"})
            if path == "/api/install":
                appid = g.get("appId") or ""
                if appid:
                    os.startfile(f"steam://install/{appid}")
                    return self._json(200, {"ok": True, "message": "已打开 Steam 安装页"})
                return self._json(400, {"ok": False, "message": "不是 Steam 游戏，无法自动安装"})
            if path == "/api/backup":
                if not core_saves:
                    return self._json(500, {"ok": False, "message": "存档模块不可用"})
                if not g.get("_saves"):
                    return self._json(400, {"ok": False, "message": "这个游戏还没有登记存档路径"})
                dst, msg = core_saves.backup({**g, "save_sources": g["_saves"]})
                return self._json(200, {"ok": bool(dst), "message": msg, "snapshot": os.path.basename(dst or "")})
            if path == "/api/restore":
                if not core_saves:
                    return self._json(500, {"ok": False, "message": "存档模块不可用"})
                game = {**g, "save_sources": g.get("_saves", [])}
                pre = ""
                if g.get("_saves"):
                    try:
                        _, pre_msg = core_saves.backup(game, note="before-restore")
                        pre = "；还原前已自动备份当前存档" if pre_msg and pre_msg.startswith("已备份") else ""
                    except Exception:
                        pre = ""
                msg = core_saves.restore(game, body.get("snapshot") or None)
                return self._json(200, {"ok": "已还原" in msg, "message": msg + pre})
            if path == "/api/snapshots":
                if not core_saves:
                    return self._json(200, {"ok": True, "items": []})
                return self._json(200, {"ok": True, "items": core_saves.snapshots({**g, "save_sources": g.get("_saves", [])})})
            if path == "/api/uninstall":
                if body.get("confirm") != "UNINSTALL":
                    return self._json(400, {"ok": False, "message": "缺少确认标记"})
                if not g.get("appId"):
                    return self._json(400, {"ok": False, "message": "本地游戏请在 Playnite 中卸载或手动删除目录"})
                msg = "已保留安装目录"
                if core_saves and g.get("_saves"):
                    _, msg = core_saves.backup({**g, "save_sources": g["_saves"]}, note="before-uninstall")
                os.startfile(f"steam://uninstall/{g['appId']}")
                return self._json(200, {"ok": True, "message": "已调用 Steam 卸载，存档已先备份"})
            self._json(404, {"ok": False, "message": "未知接口"})
        except Exception as e:
            self._json(500, {"ok": False, "message": f"{type(e).__name__}: {e}"})

    def file(self, p, ctype=None):
        try:
            if not p.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = ctype or {
                ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml",
                ".webp": "image/webp", ".woff2": "font/woff2",
            }.get(p.suffix.lower(), "application/octet-stream")
            body = p.read_bytes()
            self._send(200, body, ctype)
        except Exception as e:
            self._send(500, str(e).encode(), "text/plain")

    def media(self, rel):
        if not rel:
            return self._send(404, b"no cover", "text/plain")
        if rel.replace("\\", "/").startswith("media/"):
            full = (BASE / rel.replace("\\", os.sep)).resolve()
            try:
                full.relative_to(MEDIA.resolve())
            except Exception:
                return self._send(403, b"forbidden", "text/plain")
            if not full.is_file():
                return self._send(404, b"no file", "text/plain")
            return self._send(200, full.read_bytes(), "image/jpeg")
        full = (PLAYNITE_FILES / rel.replace("\\", os.sep)).resolve()
        try:
            full.relative_to(PLAYNITE_FILES.resolve())
        except Exception:
            return self._send(403, b"forbidden", "text/plain")
        if not full.is_file():
            return self._send(404, b"no file", "text/plain")
        self._send(200, full.read_bytes(), "image/jpeg")


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    (MEDIA / "covers").mkdir(parents=True, exist_ok=True)
    (MEDIA / "heroes").mkdir(parents=True, exist_ok=True)
    run_local_scan(force=True)
    load_library()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    srv = ThreadingHTTPServer((HOST, port), Handler)
    print(f"NOCTURNE 海报墙已启动：http://{HOST}:{port}")
    print(f"配置文件：{CONFIG_PATH if CONFIG_PATH.is_file() else '未找到，使用默认值'}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
