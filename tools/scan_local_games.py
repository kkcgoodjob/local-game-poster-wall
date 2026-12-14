# -*- coding: utf-8 -*-
"""扫描 D/E/F 三个 Game 根目录，生成 data/local_scan.json。

不追求把每个 exe 都当游戏：
- 先按 library.json 的 installDir 前缀匹配已有条目，命中就直接使用条目信息；
- 未命中的目录，只有“根目录有主 exe”或“只有一个明确的游戏子目录”才算游戏；
- hgame / galgame / zip / TIME / 日系沙盒NTR 这类多游戏容器，按直接子目录拆开；
- 压缩包只在容器层登记，并把 part1/part2 合并成一个条目；补丁、MOD、存档包不登记。
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"


def _roots_from_env():
    raw = os.environ.get("NOCTURNE_GAME_ROOTS", "")
    return [Path(x.strip()) for x in re.split(r"[;\n]+", raw) if x.strip()]


ROOTS = _roots_from_env()
CONTAINER_NAMES = {"hgame", "galgame", "zip", "time", "日系沙盒ntr"}

EXE_SKIP = (
    "unins", "uninstall", "setup", "install", "crash", "report", "dxsetup",
    "vcredist", "vc_redist", "dotnet", "unitycrashhandler", "createdump",
    "config", "launcher", "update", "repair", "register", "benchmark",
    "easyanticheat", "battleye", "anticheat", "mod", "trainer", "editor",
)
EXE_OK_NAMES = {"game.exe", "start.exe", "play.exe"}
ARCHIVE_EXT = {".zip", ".7z", ".rar", ".iso"}
ARCHIVE_SKIP = ("补丁", "汉化", "存档", "save", "mod", "font", "dll", "webcache", "照片", "壁纸", "人物卡", "备份")
SKIP_DIRS = {
    "__macosx", "redist", "redistributables", "_commonredist", "logs", "log", "backup",
    "saves", "save", "补丁", "汉化", "汉化补丁备份", "修改器", "v1任务编辑器", "__installer",
    "__overlay", "engine", "plugins", "managed", "binaries", "data", "content", "paks",
}


def norm(s: str) -> str:
    s = s.lower().replace("＊", "*")
    s = re.sub(r"[（(].*?[）)]", "", s)
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "", s)
    return s.strip()


def meaningful_exe(name: str) -> bool:
    low = name.lower()
    if low in EXE_OK_NAMES:
        return True
    if low.endswith(".exe") and not any(x in low for x in EXE_SKIP):
        return True
    return False


def safe_iter(path: Path):
    try:
        yield from path.iterdir()
    except (PermissionError, OSError):
        return


def find_exe(folder: Path, max_depth: int = 5):
    """广度优先找主 exe，跳过补丁/引擎/工具目录。"""
    queue = [(folder, 0)]
    while queue:
        cur, depth = queue.pop(0)
        if not cur.is_dir():
            continue
        exes = [p for p in safe_iter(cur) if p.is_file() and p.suffix.lower() == ".exe" and meaningful_exe(p.name)]
        if exes:
            # 优先根目录里名字像主程序的，避免先抓到配置/工具 exe
            exes.sort(key=lambda p: (0 if p.parent == folder else 1, -p.stat().st_size))
            return exes[0]
        if depth >= max_depth:
            continue
        for child in safe_iter(cur):
            if child.is_dir() and child.name.lower() not in SKIP_DIRS:
                queue.append((child, depth + 1))
    return None


def archive_base(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"(?i)\.part\d+$", "", stem)
    stem = re.sub(r"(?i)[._ -]part\d+$", "", stem)
    return stem


def collect_archives(folder: Path, one_level: bool = True):
    """收集一个目录的直接压缩包；one_level 时也收直接子目录里的压缩包。"""
    files = []
    for p in safe_iter(folder):
        if p.is_file() and p.suffix.lower() in ARCHIVE_EXT:
            files.append(p)
    if one_level:
        for sub in safe_iter(folder):
            if sub.is_dir() and sub.name.lower() not in SKIP_DIRS:
                for p in safe_iter(sub):
                    if p.is_file() and p.suffix.lower() in ARCHIVE_EXT:
                        files.append(p)
    groups: dict[str, list[Path]] = {}
    for p in files:
        base = archive_base(p.name)
        if any(x in base.lower() for x in ARCHIVE_SKIP):
            continue
        groups.setdefault(norm(base), []).append(p)
    return [{"name": archive_base(v[0].name), "paths": [str(x) for x in v]}
            for v in groups.values()]


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    if not ROOTS:
        print("未配置 gameRoots / NOCTURNE_GAME_ROOTS，跳过本地目录扫描。")
        return 0
    library_path = DATA / "library.json"
    if library_path.is_file():
        library = json.loads(library_path.read_text(encoding="utf-8"))
    else:
        library = {"games": []}
    lib_games = library.get("games", []) if isinstance(library, dict) else library
    by_path = {}
    for g in lib_games:
        p = str(g.get("installDir") or "").replace("/", "\\").lower()
        if p:
            by_path[p] = g

    def matches_under(folder: Path):
        prefix = str(folder).replace("/", "\\").lower().rstrip("\\") + "\\"
        exact = str(folder).replace("/", "\\").lower()
        return [g for p, g in by_path.items() if p == exact or p.startswith(prefix)]

    items = []
    seen_paths = set()
    seen_archives = set()

    def add_game(folder: Path, name: str, exe: Path | None, matched=None):
        key = str(folder).replace("/", "\\").lower()
        if key in seen_paths:
            return
        seen_paths.add(key)
        items.append({
            "kind": "game",
            "path": str(folder),
            "name": name or folder.name,
            "exe": str(exe) if exe else "",
            "matchedId": str(matched.get("id")) if matched else "",
        })

    def add_archives(folder: Path, one_level=True):
        for a in collect_archives(folder, one_level):
            key = "|".join(sorted(p.lower() for p in a["paths"]))
            if key in seen_archives:
                continue
            seen_archives.add(key)
            items.append({
                "kind": "archive",
                "path": a["paths"][0],
                "archivePaths": a["paths"],
                "name": a["name"],
                "exe": "",
                "matchedId": "",
            })

    def scan_one(folder: Path, parent_matches=None):
        ms = parent_matches if parent_matches is not None else matches_under(folder)
        child_dirs = [p for p in safe_iter(folder) if p.is_dir() and p.name.lower() not in SKIP_DIRS]
        child_game_dirs = [p for p in child_dirs if find_exe(p, 3)]

        # 先判断容器，不能因为容器里某个子游戏命中了库，就把整个容器当成一个游戏。
        is_container = folder.name.lower() in CONTAINER_NAMES or len(child_game_dirs) >= 2
        if is_container:
            for sub in child_dirs:
                sub_ms = matches_under(sub)
                if sub_ms:
                    add_game(sub, str(sub_ms[0].get("name") or sub.name), find_exe(sub), sub_ms[0])
                elif find_exe(sub):
                    add_game(sub, sub.name, find_exe(sub))
                else:
                    add_archives(sub)
            add_archives(folder, one_level=False)
            return

        # 已有库精确命中或路径在它下面：直接作为一个游戏，不再深入找工具 exe
        if ms:
            first = ms[0]
            exe = Path(str(first.get("exe"))) if first.get("exe") and Path(str(first.get("exe"))).exists() else find_exe(folder)
            add_game(folder, str(first.get("name") or folder.name), exe, first)
            return
        exe = find_exe(folder)
        if exe:
            name = folder.name
            if name.lower() in {"pc", "game"}:
                name = exe.stem
            add_game(folder, name, exe)
            return
        if len(child_game_dirs) == 1:
            sub = child_game_dirs[0]
            add_game(sub, sub.name, find_exe(sub))
            return
        add_archives(folder)

    for root in ROOTS:
        if not root.exists():
            continue
        for child in safe_iter(root):
            if child.is_dir():
                scan_one(child)

    out = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "roots": [str(r) for r in ROOTS],
        "counts": {
            "games": sum(1 for x in items if x["kind"] == "game"),
            "archives": sum(1 for x in items if x["kind"] == "archive"),
            "items": len(items),
            "matched": sum(1 for x in items if x.get("matchedId")),
        },
        "items": items,
    }
    (DATA / "local_scan.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out["counts"], ensure_ascii=False))
    for it in items:
        mark = "MATCH" if it["matchedId"] else "NEW  "
        print(f"{mark} [{it['kind']}] {it['name']} | {it['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
