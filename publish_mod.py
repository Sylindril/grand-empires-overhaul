"""
Auto-publisher for Grand Empires Overhaul.

  python publish_mod.py [--note "what changed"] [--dry-run]
  python publish_mod.py --save-user STEAM_ACCOUNT_NAME      (done by "Steam Login (once).bat")

1. Rebuilds the mod from the vanilla game files (build_mod.py).
2. Runs the validator; refuses to publish if it reports any new problem.
3. Uploads the mod folder as an update of the existing Workshop item through
   SteamCMD, using the login SteamCMD cached during "Steam Login (once).bat".
   Visibility and title are left exactly as set on the Workshop.

Your Steam password never passes through this script; only the account name is
kept, in publish_config.json next to this file (never inside the uploaded mod).
"""
import argparse, datetime, io, json, os, re, subprocess, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CONFIG = os.path.join(HERE, "publish_config.json")
VDF = os.path.join(HERE, "workshop_item.vdf")
APP_ID = "287450"   # Rise of Nations: Extended Edition
WORKSHOP_ID = "3854558090"   # the published Grand Empires Overhaul item
STEAMCMD_URL = "https://steamcdn-a.akamaihd.net/client/installer/steamcmd.zip"
# tools/steamcmd inside this folder (git-ignored), or next to it (the original modding PC layout)
STEAMCMD_DIRS = [os.path.join(HERE, "tools", "steamcmd"),
                 os.path.join(os.path.dirname(HERE), "tools", "steamcmd")]

def steamcmd_path():
    for d in STEAMCMD_DIRS:
        if os.path.exists(os.path.join(d, "steamcmd.exe")):
            return os.path.join(d, "steamcmd.exe")
    return os.path.join(STEAMCMD_DIRS[0], "steamcmd.exe")

def ensure_steamcmd():
    exe = steamcmd_path()
    if not os.path.exists(exe):
        print("Downloading SteamCMD from Valve ...", file=sys.stderr)
        with urllib.request.urlopen(STEAMCMD_URL, timeout=120) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extractall(os.path.dirname(exe))
    return exe

STEAMCMD = steamcmd_path()

def load_config():
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_config(cfg):
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def workshop_id_from_game(build_mod):
    """The game records the Workshop id of the local mod in mods/mod-status.txt (UTF-16):
    ID "NAME" PRIORITY ENABLED LOCAL TIMESTAMP TIMESTAMP2 AUTHOR WORKSHOPID"""
    path = os.path.join(build_mod.GAME, "mods", "mod-status.txt")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-16-le", errors="replace") as f:
        for line in f:
            parts = line.split('"')
            if len(parts) >= 3 and parts[1] == build_mod.MOD_NAME:
                rest = parts[2].split()
                if len(rest) >= 7 and rest[2] == "Yes" and rest[-1].isdigit() and rest[-1] != "0":
                    return rest[-1]
    return None

def vdf_str(s):
    return s.replace("\\", "/").replace('"', "'")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--note", default="", help="change note shown on the Workshop page")
    ap.add_argument("--dry-run", action="store_true", help="build + validate + write VDF, no upload")
    ap.add_argument("--save-user", help="remember the Steam account name (after first login)")
    ap.add_argument("--steamcmd-path", action="store_true",
                    help="download SteamCMD if needed and print its path (used by the login .bat)")
    args = ap.parse_args()

    if args.steamcmd_path:
        print(ensure_steamcmd())
        return 0

    cfg = load_config()
    if args.save_user:
        steam_cfg = os.path.join(os.path.dirname(STEAMCMD), "config", "config.vdf")
        cached = os.path.exists(steam_cfg) and "ConnectCache" in open(steam_cfg, encoding="utf-8",
                                                                        errors="replace").read()
        if not cached:
            print("Login did NOT complete (SteamCMD has no remembered login).\n"
                  "Run 'Steam Login (once).bat' again and type a fresh Steam Guard code from the app.")
            return 1
        cfg["steam_user"] = args.save_user.strip()
        save_config(cfg)
        print(f"Logged in and remembered. You can now double-click 'Publish Mod.bat'.")
        return 0

    import build_mod, validate_mod
    print("== 1/3 Building the mod")
    build_mod.main()

    print("== 2/3 Validating")
    base, mod = validate_mod.check(None), validate_mod.check(validate_mod.MOD)
    new = sorted(mod - base - validate_mod.ACCEPTED)
    if new:
        print("NOT publishing - the validator found problems:")
        for i in new:
            print("   ", i)
        return 1
    print("   OK - 0 new problems")

    item = cfg.get("workshop_id") or workshop_id_from_game(build_mod) or WORKSHOP_ID
    note = args.note or f"Update {datetime.date.today().isoformat()}"
    with open(VDF, "w", encoding="utf-8") as f:
        f.write('"workshopitem"\n{\n'
                f'\t"appid"\t\t"{APP_ID}"\n'
                f'\t"publishedfileid"\t\t"{item}"\n'
                f'\t"contentfolder"\t\t"{vdf_str(build_mod.OUT)}"\n'
                f'\t"description"\t\t"{vdf_str(build_mod.WORKSHOP_DESCRIPTION)}"\n'
                f'\t"changenote"\t\t"{vdf_str(note)}"\n'
                '}\n')
    print(f"== 3/3 Uploading to Workshop item {item}  (note: {note})")
    if args.dry_run:
        print("   dry run - not uploading. VDF written to", VDF)
        return 0
    user = cfg.get("steam_user")
    if not user:
        print('Not logged in yet: double-click "Steam Login (once).bat" first.')
        return 1
    if not os.path.exists(STEAMCMD):
        print("SteamCMD missing:", STEAMCMD)
        return 1
    proc = subprocess.run([STEAMCMD, "+login", user, "+workshop_build_item", VDF, "+quit"],
                          capture_output=True, text=True, errors="replace")
    out = proc.stdout + proc.stderr
    tail = [l for l in out.splitlines() if l.strip()][-12:]
    print("\n".join("   " + l for l in tail))
    ok = "Success" in out and not re.search(r"\bERROR\b", out)
    if ok:
        print(f"\nPublished. Steam will update the mod on your other PCs automatically.\n"
              f"https://steamcommunity.com/sharedfiles/filedetails/?id={item}")
        return 0
    if "password" in out.lower() or "Two-factor" in out or "Steam Guard" in out:
        print('\nSteamCMD needs you to log in again: double-click "Steam Login (once).bat".')
    else:
        print("\nUpload failed - see the SteamCMD messages above.")
    return 1

if __name__ == "__main__":
    sys.exit(main())
