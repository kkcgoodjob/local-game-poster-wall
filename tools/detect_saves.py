# -*- coding: utf-8 -*-
"""自动识别单个游戏的存档目录。

原则：
- 只读扫描常见存档锚点，不修改任何文件。
- 名称匹配保守：命中率优先于覆盖率，宁可少列也不列错。
- 结果缓存到 data/save_locations.json；安装目录变化或手动重扫时失效。
"""
import json
import os
import re
import sys
import time
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
APPDATA = HOME / "AppData" / "Roaming"
LOCALAPPDATA = HOME / "AppData" / "Local"
LOCALLOW = HOME / "AppData" / "LocalLow"
DOCUMENTS = HOME / "Documents"
MYGAMES = DOCUMENTS / "My Games"
SAVEDGAMES = HOME / "Saved Games"
RENPY_DIR = APPDATA / "RenPy"
PUBLIC_DOCS = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents"


def _steam_roots():
    raw = os.environ.get("NOCTURNE_STEAM_ROOTS", "")
    roots = [Path(x.strip()) for x in re.split(r"[;\n]+", raw) if x.strip()]
    userdata = os.environ.get("NOCTURNE_STEAM_USERDATA", "")
    if userdata:
        roots.append(Path(userdata).parent)
    return roots


STEAM_ROOTS = _steam_roots()
PRIMARY_STEAMID = os.environ.get("NOCTURNE_STEAM_ID", "")
BASE = Path(__file__).resolve().parents[1]
CACHE = BASE / "data" / "save_locations.json"
CACHE_VERSION = 2

SKIP_DIR = {
    "cache", "crashes", "logs", "log", "temp", "tmp", "screenshots", "backtrace", "crashpad",
    "chromium-cache", "webcache", "imagecache", "sentry", "shadercache", "shader_cache",
    "node_modules", "binaries", "content", "engine", "config", "diagnostics", "dump",
}
# AppData 里常见的程序级目录，不是某款游戏的存档；避免短名误命中。
JUNK_DIR = {
    "cef", "packages", "placeholder", "programs", "temp", "microsoft", "google", "nvidia",
    "steam", "epicgameslauncher", "ubisoft", "ea", "battle.net", "wonderful", "publisher",
    "crashreportclient", "virtualstore", "connecteddevicesplatform", "comms", "d3dscache",
    "placeholdertilelogofolder", "pixel shaders", "amd", "intel", "obs", "discord", "spotify",
}
SAVE_DIR_HINT = re.compile(r"^(_?save[s]?|savedata|save_data|savegame[s]?|游戏存档|存档|profile|userdata|user_data|slot[s]?)$", re.I)


def norm(s):
    return re.sub(r"[^a-z0-9\u3040-\u30ff\u4e00-\u9fff]", "", str(s or "").lower())


def bigrams(s):
    out = set()
    for chunk in re.findall(r"[\u4e00-\u9fff\u3040-\u30ff]+", s):
        if len(chunk) == 1:
            continue
        out.update(chunk[i:i + 2] for i in range(len(chunk) - 1))
    return out


def tokens(s):
    return set(re.findall(r"[a-z0-9]{3,}", s)) | bigrams(s)


def _substring_ok(k, c):
    """包含匹配门槛：中文按子串即可；英文短词容易误命中厂商目录，要求更长或前缀/高占比。"""
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", k):
        return len(k) >= 2 and k in c
    if len(k) < 5:
        return False
    if c.startswith(k):
        return True
    return k in c and len(k) / max(len(c), 1) >= 0.55


def name_score(keys, candidate):
    """0~1；低于 0.55 视为不可信。"""
    c = norm(candidate)
    if len(c) < 2 or c in GENERIC_TOKENS:
        return 0.0
    best = 0.0
    for k in keys:
        if not k or k in GENERIC_TOKENS:
            continue
        if k == c:
            best = max(best, 1.0)
        elif _substring_ok(k, c) or _substring_ok(c, k):
            best = max(best, 0.8)
        else:
            kt, ct = tokens(k), tokens(c)
            if kt and ct:
                inter = len(kt & ct)
                if inter:
                    best = max(best, 0.62 * inter / max(len(kt), len(ct)) + 0.1)
    return best


BACKUP_DIR_RE = re.compile(r"pre_restore|_backup|backup_|_bak$|快照|还原前", re.I)


GENERIC_TOKENS = {
    "game", "games", "hgame", "galgame", "steam", "steamapps", "common",
    "steamLibrary".lower(), "library", "pc", "www", "data", "save", "saves",
    "savedata", "appdata", "local", "locallow", "roaming", "userdata",
    "documents", "mygames", "savedgames", "download", "downloads", "tmp",
    "temp", "programfiles", "windows", "android", "ios", "apk", "archive",
    "archives", "压缩包", "游戏", "单机游戏", "汉化", "汉化版",
}


def add_key(keys, raw):
    n = norm(raw)
    if len(n) >= 3 and n not in GENERIC_TOKENS and n not in keys:
        keys.append(n)
    # 版本号/平台后缀会破坏包含匹配，额外抽出英文词和中文片段。
    for tok in re.findall(r"[a-z]{4,}", n):
        if tok not in GENERIC_TOKENS and tok not in keys:
            keys.append(tok)
    for tok in re.findall(r"[\u4e00-\u9fff]{2,}", n):
        if tok not in GENERIC_TOKENS and tok not in keys:
            keys.append(tok)


def name_keys(game):
    keys = []
    for raw in (game.get("name"), game.get("altName"), game.get("originalName")):
        s = str(raw or "")
        s = re.sub(r"【[^】]*】|\[[^\]]*\]|（[^）]*）|\([^)]*\)", " ", s)
        s = re.sub(r"\b(v|build\.?)[\d.]+.*$", " ", s, flags=re.I)
        s = re.sub(r"\b(p2p|drmfree|dlc|remake|官中|汉化版?|步兵版|无密码|单机.*|pc\+安卓.*)\b", " ", s, flags=re.I)
        s = re.sub(r"[_\-./|·:：]+", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        add_key(keys, s)
        add_key(keys, re.split(r"[/／]", s)[0])
    # 汉化组常把目录改成中文名、exe 保留英文名；路径本身也是强线索。
    for p in (game.get("installDir"), game.get("exe")):
        if not p:
            continue
        path = Path(str(p))
        add_key(keys, path.stem if path.suffix else path.name)
        for parent in list(path.parents)[:3]:
            add_key(keys, parent.name)
    return keys


def has_content(p):
    try:
        for entry in os.scandir(p):
            return True
    except OSError:
        return False
    return False


def looks_like_save(p):
    """目录里要有非缓存文件，避免把空壳/纯配置目录当存档。"""
    if not p.is_dir() or not has_content(p):
        return False
    hits = 0
    try:
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIR and not BACKUP_DIR_RE.search(d)]
            real = [f for f in files if not f.lower().endswith((".log", ".tmp", ".dmp"))]
            hits += len(real)
            if hits >= 2 or root.count(os.sep) - str(p).count(os.sep) >= 3:
                break
    except OSError:
        return False
    return hits >= 1


def add(items, label, path, source, score=1.0):
    p = Path(path)
    key = str(p).lower()
    if any(str(x["path"]).lower() == key for x in items):
        return
    items.append({
        "label": label,
        "path": str(p),
        "source": source,
        "score": round(score, 2),
        "exists": p.is_dir(),
    })


def scan_children(root, keys, items, label, source, depth=1, threshold=0.55):
    root = Path(root)
    if not root.is_dir():
        return
    try:
        children = [c for c in root.iterdir() if c.is_dir()]
    except OSError:
        return
    for child in children[:400]:
        if child.name.lower() in SKIP_DIR or child.name.lower() in JUNK_DIR or BACKUP_DIR_RE.search(child.name):
            continue
        s = name_score(keys, child.name)
        if s >= threshold and looks_like_save(child):
            add(items, label, child, source, s)
        elif depth > 1:
            # LocalLow 这类 company/game 结构
            try:
                grand = [g for g in child.iterdir() if g.is_dir()][:80]
            except OSError:
                continue
            for g in grand:
                if g.name.lower() in JUNK_DIR or BACKUP_DIR_RE.search(g.name):
                    continue
                s2 = name_score(keys, g.name)
                if s2 >= threshold and looks_like_save(g):
                    add(items, label, g, source, s2)


def scan_save_subdirs(install_dir, keys, items, max_depth=4):
    """在安装目录下找 save/savedata/存档 等目录。

    破解/RPGM/Ren'Py 的存档层不固定：可能在根目录 save、www/save、game/saves，
    所以做限深递归；命中存档名后不再继续往下钻。
    """
    if not install_dir:
        return
    root = Path(install_dir)
    if not root.is_dir():
        return
    root_depth = len(root.parts)
    try:
        for dirpath, dirnames, _ in os.walk(root):
            depth = len(Path(dirpath).parts) - root_depth
            if depth >= max_depth:
                dirnames[:] = []
            kept = []
            for name in dirnames:
                low = name.lower()
                full = Path(dirpath) / name
                if low in SKIP_DIR or BACKUP_DIR_RE.search(name):
                    continue
                if SAVE_DIR_HINT.match(name) and looks_like_save(full):
                    rel = os.path.relpath(full, root)
                    add(items, f"安装目录/{rel}", full, "install-save", 0.9)
                    continue  # 存档目录内部不需要再扫
                kept.append(name)
            dirnames[:] = kept
    except OSError:
        return


def scan_appid(appid, items, primary=None):
    appid = str(appid or "")
    primary = PRIMARY_STEAMID if primary is None else primary
    if not appid:
        return
    candidates = []
    for userdir in STEAM_ROOTS + [Path(r"C:\Program Files (x86)\Steam")]:
        ud = userdir / "userdata"
        if not ud.is_dir():
            continue
        try:
            for acc in ud.iterdir():
                p = acc / appid / "remote"
                if p.is_dir() and has_content(p):
                    try:
                        count = sum(1 for _ in p.rglob("*") if _.is_file())
                    except OSError:
                        count = 0
                    candidates.append((acc.name == str(primary), count, p))
        except OSError:
            continue
    # 只展示主账号；没有主账号时取文件最多的前两个（家庭共享账号），避免刷屏。
    candidates.sort(key=lambda x: (not x[0], -x[1]))
    picked = [c for c in candidates if c[0]][:1] or candidates[:2]
    for _, _, p in picked:
        add(items, "Steam 云存档", p, "steam-userdata")
    for p in (
        APPDATA / "Goldberg SteamEmu Saves" / appid / "remote",
        PUBLIC_DOCS / "Steam" / "CODEX" / appid / "remote",
        PUBLIC_DOCS / "Steam" / "RUNE" / appid / "remote",
        PUBLIC_DOCS / "EMPRESS" / appid / "remote",
        PUBLIC_DOCS / "Steam" / appid / "remote",
    ):
        if p.is_dir() and has_content(p):
            add(items, "模拟器存档", p, "emulator")


def detect(game):
    keys = name_keys(game)
    items = []
    scan_appid(game.get("appId"), items)

    scan_children(MYGAMES, keys, items, "文档/My Games", "documents")
    scan_children(SAVEDGAMES, keys, items, "Saved Games", "savedgames")
    scan_children(RENPY_DIR, keys, items, "Ren'Py 存档", "renpy")
    scan_children(APPDATA, keys, items, "AppData/Roaming", "roaming")
    scan_children(LOCALAPPDATA, keys, items, "AppData/Local", "local")
    scan_children(LOCALLOW, keys, items, "AppData/LocalLow", "locallow", depth=2)
    scan_children(DOCUMENTS, keys, items, "文档", "documents")

    scan_save_subdirs(game.get("installDir"), keys, items)
    items.sort(key=lambda x: (0 if x["source"] in ("steam-userdata", "emulator") else 1, -x["score"]))
    return items


def fingerprint(game):
    return "|".join([str(game.get("installDir") or ""), str(game.get("exe") or ""), str(game.get("appId") or "")])


def load_cache():
    if not CACHE.is_file():
        return {}
    try:
        return json.loads(CACHE.read_text(encoding="utf-8")).get("items", {})
    except Exception:
        return {}


def save_cache(items):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"generated": time.strftime("%F %T"), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")


def detect_cached(game, force=False):
    gid = str(game.get("id") or "")
    cache = load_cache()
    node = cache.get(gid) or {}
    fp = fingerprint(game)
    if not force and node.get("fingerprint") == fp and node.get("v") == CACHE_VERSION:
        return node.get("saves", []), True
    found = detect(game)
    cache[gid] = {"v": CACHE_VERSION, "fingerprint": fp, "name": game.get("name"), "saves": found, "time": time.strftime("%F %T")}
    save_cache(cache)
    return found, False


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    gid = sys.argv[1] if len(sys.argv) > 1 else ""
    lib = json.loads((BASE / "data" / "library.json").read_text(encoding="utf-8"))
    for g in lib.get("games", []):
        if g.get("id") == gid:
            print(json.dumps(detect_cached(g, force=True), ensure_ascii=False, indent=1))
            break
    else:
        print("用法: python tools/detect_saves.py <gameId>")