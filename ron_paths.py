"""
Locate the Rise of Nations: Extended Edition install on this PC.

Order: the RON_GAME_DIR environment variable, then every Steam library listed by
Steam (registry + steamapps/libraryfolders.vdf), then the default Steam folders.
"""
import os, re

GAME_SUBDIR = os.path.join("steamapps", "common", "Rise of Nations")
MARKER = "riseofnations.exe"

def _steam_roots():
    roots = []
    try:
        import winreg
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(os.path.normpath(winreg.QueryValueEx(k, value)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    return roots + [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]

def steam_libraries():
    libs = []
    for root in _steam_roots():
        libs.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            with open(vdf, encoding="utf-8", errors="replace") as f:
                for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                    libs.append(os.path.normpath(m.group(1).replace("\\\\", "\\")))
    unique, seen = [], set()
    for lib in libs:
        if lib.lower() not in seen:
            seen.add(lib.lower())
            unique.append(lib)
    return unique

def find_game():
    env = os.environ.get("RON_GAME_DIR")
    if env:
        if os.path.exists(os.path.join(env, MARKER)):
            return os.path.normpath(env)
        raise SystemExit(f"RON_GAME_DIR={env} does not contain {MARKER}")
    for lib in steam_libraries():
        game = os.path.join(lib, GAME_SUBDIR)
        if os.path.exists(os.path.join(game, MARKER)):
            return game
    raise SystemExit("Could not find Rise of Nations in any Steam library. "
                     "Set RON_GAME_DIR to the game folder (the one containing riseofnations.exe).")

if __name__ == "__main__":
    print(find_game())
