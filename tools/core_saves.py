# -*- coding: utf-8 -*-
"""存档备份 / 还原 / 正版→破解迁移 / 卸载保档"""
import os, re, json, time, shutil, subprocess, winreg

HOME = os.path.expanduser("~")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(BASE, "data", "library.json")
SNAP = os.environ.get(
    "NOCTURNE_SAVE_BACKUP_DIR",
    os.path.join(BASE, "data", "save-snapshots"),
)
PUBLIC = os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents")
STEAM_USERDATA = os.environ.get("NOCTURNE_STEAM_USERDATA", "")

ANCHORS = {
    "LocalLow": os.path.join(HOME, "AppData", "LocalLow"),
    "Local": os.path.join(HOME, "AppData", "Local"),
    "Roaming": os.path.join(HOME, "AppData", "Roaming"),
    "Saved Games": os.path.join(HOME, "Saved Games"),
    "Documents": os.path.join(HOME, "Documents"),
}
if STEAM_USERDATA:
    ANCHORS["Steam云存档"] = STEAM_USERDATA

SKIP_DIR = {"cache", "crashes", "logs", "log", "temp", "tmp", "screenshots", "backtrace",
            "chromium-cache", "webcache", "imagecache", "unity", "sentry"}


def load_lib():
    if not os.path.isfile(LIB):
        return {"games": []}
    return json.load(open(LIB, encoding="utf-8"))


def save_lib(data):
    json.dump(data, open(LIB, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def steamid64():
    """从注册表 ActiveUser 推 SteamID64"""
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess")
        uid, _ = winreg.QueryValueEx(k, "ActiveUser")
        if uid:
            return str(76561197960265728 + int(uid))
    except Exception:
        pass
    return ""


def account_id(steamid):
    return str(int(steamid) - 76561197960265728)


def _copy(src, dst, log):
    n = 0
    size = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIR]
        rel = os.path.relpath(root, src)
        t = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(t, exist_ok=True)
        for f in files:
            sp = os.path.join(root, f)
            try:
                sz = os.path.getsize(sp)
                if sz > 200 * 1024 * 1024:
                    continue
                shutil.copy2(sp, os.path.join(t, f))
                n += 1
                size += sz
            except Exception as e:
                log.append(f"跳过 {sp}: {e}")
    return n, size


def backup(game, note="manual"):
    """把该游戏所有存档位置复制到 存档快照/<游戏>/<时间戳>/"""
    srcs = game.get("save_sources") or []
    if not srcs:
        return None, "该游戏还没有登记存档路径"
    ts = time.strftime("%Y%m%d-%H%M%S")
    dst = os.path.join(SNAP, safe(game["name"]), ts)
    log = []
    total = 0
    for s in srcs:
        p = s["path"]
        if not os.path.isdir(p):
            continue
        rel = os.path.relpath(p, ANCHORS.get(s["label"], os.path.dirname(p)))
        target = os.path.join(dst, s["label"], rel)
        n, sz = _copy(p, target, log)
        total += sz
    if not os.path.isdir(dst):
        return None, "存档目录不存在，无法备份"
    meta = {"game": game["name"], "time": ts, "note": note, "sources": srcs, "log": log[:20]}
    json.dump(meta, open(os.path.join(dst, "_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return dst, f"已备份到 {dst}（{round(total/1048576,1)} MB）"


def snapshots(game):
    d = os.path.join(SNAP, safe(game["name"]))
    if not os.path.isdir(d):
        return []
    return sorted([x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))], reverse=True)


def restore(game, snap=None):
    d = os.path.join(SNAP, safe(game["name"]))
    snaps = snapshots(game)
    if not snaps:
        return "没有可用的快照"
    snap = snap or snaps[0]
    root = os.path.join(d, snap)
    meta_p = os.path.join(root, "_meta.json")
    if not os.path.isfile(meta_p):
        return "快照缺少 _meta.json"
    meta = json.load(open(meta_p, encoding="utf-8"))
    log = []
    n = 0
    for s in meta["sources"]:
        anchor = ANCHORS.get(s["label"], "")
        rel = os.path.relpath(s["path"], anchor) if anchor else ""
        src = os.path.join(root, s["label"], rel)
        if not os.path.isdir(src):
            continue
        os.makedirs(s["path"], exist_ok=True)
        k, _ = _copy(src, s["path"], log)
        n += k
    return f"已还原 {snap}，共 {n} 个文件"


def detect_emulator(crack_dir, appid):
    """判断破解版用的模拟器"""
    if os.path.isfile(os.path.join(crack_dir, "tenoke.ini")):
        return "tenoke"
    ini = os.path.join(crack_dir, "steam_emu.ini")
    if os.path.isfile(ini):
        try:
            txt = open(ini, encoding="utf-8", errors="ignore").read().lower()
        except Exception:
            txt = ""
        if "rune" in txt or "rune" in crack_dir.lower():
            return "rune"
        return "codex"
    if os.path.isdir(os.path.join(crack_dir, "steam_settings")):
        return "steam_settings"
    if appid and os.path.isdir(os.path.join(HOME, "AppData", "Roaming", "Goldberg SteamEmu Saves", appid)):
        return "goldberg"
    if appid and os.path.isdir(os.path.join(PUBLIC, "EMPRESS", appid)):
        return "empress"
    if appid and os.path.isdir(os.path.join(PUBLIC, "Steam", "CODEX", appid)):
        return "codex"
    if appid and os.path.isdir(os.path.join(PUBLIC, "Steam", "RUNE", appid)):
        return "rune"
    return "unknown"


def target_for(emu, appid, crack_dir):
    if emu == "goldberg":
        p = os.path.join(HOME, "AppData", "Roaming", "Goldberg SteamEmu Saves", appid, "remote")
    elif emu == "codex":
        p = os.path.join(PUBLIC, "Steam", "CODEX", appid, "remote")
    elif emu == "rune":
        p = os.path.join(PUBLIC, "Steam", "RUNE", appid, "remote")
    elif emu == "empress":
        p = os.path.join(PUBLIC, "EMPRESS", appid, "remote")
    elif emu == "tenoke":
        p = os.path.join(crack_dir, "SteamData")
    else:
        p = os.path.join(crack_dir, "steam_settings", "save")
    return p


def _write_steamid(emu, appid, target, steamid, crack_dir, log):
    acc = account_id(steamid)
    if emu == "goldberg":
        sdir = os.path.join(os.path.dirname(target), "settings")
        os.makedirs(sdir, exist_ok=True)
        open(os.path.join(sdir, "user_steam_id.txt"), "w", encoding="utf-8").write(steamid)
        log.append(f"写入 {sdir}\\user_steam_id.txt = {steamid}（仅对 AppID {appid} 生效）")
    elif emu in ("codex", "rune"):
        ini = os.path.join(crack_dir, "steam_emu.ini")
        if os.path.isfile(ini):
            patch_ini(ini, "AccountId", acc, log)
    elif emu == "empress":
        sdir = os.path.join(os.path.dirname(target), "settings")
        os.makedirs(sdir, exist_ok=True)
        open(os.path.join(sdir, "user_steam_id.txt"), "w", encoding="utf-8").write(steamid)
        log.append(f"写入 EMPRESS settings\\user_steam_id.txt = {steamid}")
    elif emu == "tenoke":
        ini = os.path.join(crack_dir, "tenoke.ini")
        if os.path.isfile(ini):
            patch_ini(ini, "account", steamid, log)


def patch_ini(path, key, value, log):
    try:
        lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    except Exception as e:
        log.append(f"读取 {path} 失败: {e}")
        return
    found = False
    new = []
    for line in lines:
        m = re.match(r"^(\s*#?\s*%s\s*=\s*)(.*)$" % re.escape(key), line, re.I)
        if m:
            new.append(f"{m.group(1)}{value}")
            found = True
        else:
            new.append(line)
    if not found:
        new.append(f"{key}={value}")
    open(path, "w", encoding="utf-8").write("\n".join(new) + "\n")
    log.append(f"修改 {os.path.basename(path)}: {key}={value}")


def plan_migrate(game, crack_dir):
    """返回迁移计划（不落盘），供 UI 预览确认"""
    srcs = game.get("save_sources") or []
    appid = game.get("appid") or ""
    if not appid and os.path.isfile(os.path.join(crack_dir, "steam_appid.txt")):
        appid = open(os.path.join(crack_dir, "steam_appid.txt")).read().strip()
    emu = detect_emulator(crack_dir, appid)
    target = target_for(emu, appid, crack_dir)
    steamid = steamid64()
    plan = {
        "appid": appid, "emulator": emu, "target": target, "steamid": steamid,
        "sources": srcs,
        "cloud_sources": [s for s in srcs if s["label"] == "Steam云存档"],
        "local_sources": [s for s in srcs if s["label"] != "Steam云存档"],
        "note": "",
    }
    if not srcs:
        plan["note"] = "没有登记的存档路径，无法迁移"
    elif not plan["cloud_sources"]:
        plan["note"] = "该游戏存档不在 Steam 云目录（如 Unity 的 LocalLow），破解版读的是同一路径，通常无需复制；只需对齐 SteamID。"
    return plan


def migrate(game, crack_dir):
    plan = plan_migrate(game, crack_dir)
    log = []
    if not plan["sources"]:
        return plan, "没有存档路径，无法迁移"
    # 先备份目标
    if os.path.isdir(plan["target"]) and any(os.scandir(plan["target"])):
        bdir = os.path.join(SNAP, safe(game["name"]), "crack-before-" + time.strftime("%Y%m%d-%H%M%S"))
        _copy(plan["target"], bdir, log)
        log.append(f"已备份破解版原存档到 {bdir}")
    os.makedirs(plan["target"], exist_ok=True)
    n = 0
    for s in plan["cloud_sources"]:
        if os.path.isdir(s["path"]):
            k, _ = _copy(s["path"], plan["target"], log)
            n += k
    if plan["appid"]:
        _write_steamid(plan["emulator"], plan["appid"], plan["target"], plan["steamid"], crack_dir, log)
    plan["log"] = log
    plan["files"] = n
    plan["note"] = (plan["note"] + " " if plan["note"] else "") + f"已复制 {n} 个文件"
    return plan, f"迁移完成：{n} 个文件 → {plan['target']}"


def uninstall(game, remove_dir=False):
    """卸载：先备份，再交给 Steam 或删目录"""
    b, msg = backup(game, note="before-uninstall")
    appid = game.get("appid")
    if appid and game.get("source") == "steam":
        os.startfile(f"steam://uninstall/{appid}")
        return b, "已调用 Steam 卸载（存档已先备份）"
    d = game.get("install_dir") or ""
    if remove_dir and d and os.path.isdir(d):
        try:
            shutil.rmtree(d, ignore_errors=True)
            return b, f"已删除安装目录 {d}（存档已备份）"
        except Exception as e:
            return b, f"删除失败：{e}"
    return b, "已保留安装目录，仅备份存档"


def safe(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name)[:60]
