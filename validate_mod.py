"""
Validator for Grand Empires Overhaul.

Runs the same consistency checks on the vanilla game data and on vanilla+mod,
then reports only the problems the mod introduced (pre-existing quirks of the
base game are filtered out). Checks: XML well-formedness, every cross-reference
(WHERE / FROM / JUMP / GRAFT / PREQ / bonus PREQ), graphics + art files on disk,
help + display-name entries, button-grid collisions, upgrade-line cycles and
string-hash collisions.
"""
import os, re, sys, itertools
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ron_paths import find_game  # noqa: E402

GAME = find_game()              # any Steam library; override with RON_GAME_DIR
VAN = os.path.join(GAME, "Data")
MOD = os.path.join(GAME, "mods", "Grand Empires Overhaul", "Data")
NONE = {"none", "disable", ""}

def rd(path):
    with open(path, encoding="latin-1", newline="") as f:
        return f.read()

def load(name, overlay):
    p = os.path.join(overlay, name) if overlay else None
    return rd(p) if p and os.path.exists(p) else rd(os.path.join(VAN, name))

def get(b, k):
    m = re.search(rf"<{k}>(.*?)</{k}>", b, re.S)
    return (m.group(1).strip() if m else "")

def blocks(t, tag):
    return re.findall(rf"<{tag}>.*?</{tag}>", t, re.S)

def lc(s): return s.strip().lower()

def check(overlay):
    issues = set()
    # 0. The exe demands EXACT entry counts (NUM_UNITTYPES, NUM_BUILDTYPES, NUM_TECHTYPES,
    #    NUM_CRAFTTYPES, NUM_BONUSTYPES, NUM_TRIBES, NUM_GATHER_LAND, NUM_FORM_ALL, NUM_OPTIONS...).
    def count(name, pattern, section=None):
        txt = load(name, overlay)
        if section:
            a, b = section
            txt = txt[txt.index(a):txt.index(b)]
        return len(re.findall(pattern, txt, re.S))
    def vcount(name, pattern, section=None):
        txt = rd(os.path.join(VAN, name))
        if section:
            a, b = section
            txt = txt[txt.index(a):txt.index(b)]
        return len(re.findall(pattern, txt, re.S))
    fixed = [("unitrules.xml", r"<UNIT>", None), ("buildingrules.xml", r"<BUILDING>", None),
             ("techrules.xml", r"<TECH>", None), ("craftrules.xml", r"<CRAFT>", None),
             ("rules.xml", r"<BONUS>", ("<TECHBONUSES", "</TECHBONUSES>")),
             ("rules.xml", r"<TRIBE>", ("<TRIBES>", "</TRIBES>")),
             ("rules.xml", r"<LAND>", ("<LANDS>", "</LANDS>")),
             ("rules.xml", r"<FORM>", ("<FORMATIONS>", "</FORMATIONS>")),
             ("options.xml", r"<OPTION[ >]", None), ("goods.xml", r"<GOOD[ >]", None)]
    for name, pat, sec in fixed:
        if not os.path.exists(os.path.join(VAN, name)):
            continue
        a, b = count(name, pat, sec), vcount(name, pat, sec)
        if a != b:
            issues.add(f"FATAL: {name} has {a} {pat} entries, game requires exactly {b}")

    # 1. XML well-formed
    files = os.listdir(overlay) if overlay else []
    for f in files:
        if f.endswith(".xml"):
            txt = re.sub(r"^\s*<\?xml[^>]*\?>", "", load(f, overlay))
            try:
                ET.fromstring(txt)
            except ET.ParseError as e:
                issues.add(f"XML parse error in {f}: {e}")

    U = blocks(load("unitrules.xml", overlay), "UNIT")
    B = blocks(load("buildingrules.xml", overlay), "BUILDING")
    T = blocks(load("techrules.xml", overlay), "TECH")
    rules = load("rules.xml", overlay)
    typenames = load("typenames.xml", overlay)
    helptxt = load("help.xml", overlay)
    ugfx = load("unit_graphics.xml", overlay)
    bgfx = load("building_graphics.xml", overlay)

    units = [{k: get(b, k) for k in ("NAME","GRAPH","WHERE","FROM","JUMP","GRAFT","PREQ0","PREQ1",
              "TRIBE_MASK","GRID_X","GRID_Y","TYPENAME","FLAGS")} for b in U]
    blds = [{k: get(b, k) for k in ("NAME","GRAPH","PREQ0","PREQ1","PREQ2","FROM","TYPENAME","CAT",
             "GRID_X","GRID_Y")} for b in B]
    techs = [{k: get(b, k) for k in ("NAME","WHERE","PREQ0","PREQ1","PREQ2","GRID_X","GRID_Y")} for b in T]

    unames = {lc(u["NAME"]) for u in units}
    bnames = {lc(b["NAME"]) for b in blds}
    tnames = {lc(t["NAME"]) for t in techs}
    strings = set(re.findall(r'<STRING hash="\d+"[^>]*>([^<]*)</STRING>', typenames))
    helps = set(re.findall(r'<ENTRY name="([^"]+)"', helptxt))
    ug = {}
    for name, attrs in re.findall(r'<UNIT name="([^"]+)"([^>]*)>', ugfx):
        ug.setdefault(name.split("-")[0], []).append(attrs)
    bg = {}
    for name, attrs in re.findall(r'<BUILD name="([^"]+)"([^>]*)>', bgfx):
        bg.setdefault(name.split("-")[0], []).append(attrs)

    preq_ok = tnames | unames | bnames | NONE | {"none"}
    def art_missing(attrs):
        out = []
        for key in ("model", "texture", "zbuffer"):
            m = re.search(rf'{key}="([^"]+)"', attrs)
            if m:
                p = os.path.normpath(os.path.join(GAME, m.group(1)))
                if not os.path.exists(p):
                    out.append(m.group(1))
        return out

    active_units = [u for u in units if lc(u["WHERE"]) not in NONE and "1" in u["TRIBE_MASK"]]
    for u in units:
        n = u["NAME"]
        if lc(u["WHERE"]) not in NONE and lc(u["WHERE"]) not in bnames:
            issues.add(f"unit {n}: WHERE '{u['WHERE']}' is not a building")
        for k in ("FROM", "JUMP", "GRAFT"):
            if lc(u[k]) not in NONE and lc(u[k]) not in unames:
                issues.add(f"unit {n}: {k} '{u[k]}' is not a unit")
        for k in ("PREQ0", "PREQ1"):
            if lc(u[k]) not in preq_ok:
                issues.add(f"unit {n}: {k} '{u[k]}' unknown")
    masks = {}
    for x in units:
        if x["TRIBE_MASK"].isdigit():
            masks[lc(x["NAME"])] = masks.get(lc(x["NAME"]), 0) | int(x["TRIBE_MASK"], 2)
    for u in active_units:
        if lc(u["GRAFT"]) not in NONE and lc(u["GRAFT"]) != lc(u["NAME"]) and u["TRIBE_MASK"].isdigit():
            if int(u["TRIBE_MASK"], 2) & masks.get(lc(u["GRAFT"]), 0):
                issues.add(f"unit {u['NAME']} REPLACES {u['GRAFT']} (graft) for mask {u['TRIBE_MASK']}")
    for u in active_units:
        n, g = u["NAME"], u["GRAPH"]
        if g not in ug:
            issues.add(f"unit {n}: no unit_graphics for {g}")
        else:
            for a in ug[g]:
                for miss in art_missing(a):
                    issues.add(f"unit {n} ({g}): art file missing {miss}")
        if g not in helps:
            issues.add(f"unit {n}: no help entry {g}")
        if u["TYPENAME"] and u["TYPENAME"] not in strings:
            issues.add(f"unit {n}: display name '{u['TYPENAME']}' not in typenames")

    for b in blds:
        if lc(b["PREQ0"]) == "disable":
            continue
        n, g = b["NAME"], b["GRAPH"]
        for k in ("PREQ0", "PREQ1", "PREQ2"):
            if lc(b[k]) not in preq_ok:
                issues.add(f"building {n}: {k} '{b[k]}' unknown")
        if lc(b["FROM"]) not in NONE and lc(b["FROM"]) not in bnames:
            issues.add(f"building {n}: FROM '{b['FROM']}' unknown")
        if g not in bg:
            issues.add(f"building {n}: no building_graphics for {g}")
        else:
            for a in bg[g]:
                for miss in art_missing(a):
                    issues.add(f"building {n} ({g}): art file missing {miss}")
        if g not in helps:
            issues.add(f"building {n}: no help entry {g}")
        if b["TYPENAME"] and b["TYPENAME"] not in strings:
            issues.add(f"building {n}: display name '{b['TYPENAME']}' not in typenames")

    for t in techs:
        n = t["NAME"]
        if lc(t["WHERE"]) not in bnames:
            issues.add(f"tech {n}: WHERE '{t['WHERE']}' not a building")
        for k in ("PREQ0", "PREQ1", "PREQ2"):
            if lc(t[k]) not in preq_ok:
                issues.add(f"tech {n}: {k} '{t[k]}' unknown")
        if n not in strings:
            issues.add(f"tech {n}: name not in typenames")

    tb = rules[rules.index("<TECHBONUSES"):rules.index("</TECHBONUSES>")]
    for i, p in enumerate(re.findall(r'<BONUS>.*?<PREQ preq0="([^"]*)"', tb, re.S)):
        if lc(p) not in tnames | NONE | {"none"}:
            issues.add(f"bonus #{i}: PREQ '{p}' is not a tech")

    # grid collisions (units + techs share a building's command panel)
    def line_root(name, seen=None):
        seen = seen or set()
        u = next((x for x in units if x["NAME"] == name), None)
        if not u or lc(u["FROM"]) in NONE or name in seen:
            return name
        seen.add(name)
        return line_root(u["FROM"], seen)
    cells = {}
    for u in active_units:
        key = (lc(u["WHERE"]), u["GRID_X"], u["GRID_Y"])
        cells.setdefault(key, []).append(("U", u["NAME"], int(u["TRIBE_MASK"], 2) if u["TRIBE_MASK"].isdigit() else -1))
    for t in techs:
        if lc(t["PREQ0"]) == "disable":
            continue
        key = (lc(t["WHERE"]), t["GRID_X"], t["GRID_Y"])
        cells.setdefault(key, []).append(("T", t["NAME"], -1))
    techmap = {t["NAME"]: t for t in techs}
    def tech_chain(n, d=0):
        t = techmap.get(n)
        if not t or d > 20 or lc(t["PREQ1"]) in NONE or t["PREQ1"] not in techmap or techmap[t["PREQ1"]]["WHERE"] != t["WHERE"]:
            return n
        return tech_chain(t["PREQ1"], d + 1)
    for key, items in cells.items():
        for a, b in itertools.combinations(items, 2):
            if a[1] == b[1]:
                continue
            if a[0] == b[0] == "U":
                if a[2] & b[2] == 0:
                    continue
                ra, rb = line_root(a[1]), line_root(b[1])
                if ra == rb or ra == b[1] or rb == a[1]:
                    continue
            if a[0] == b[0] == "T" and tech_chain(a[1]) == tech_chain(b[1]):
                continue
            issues.add(f"grid collision in {key[0]} at ({key[1]},{key[2]}): {a[1]} / {b[1]}")
    bcells = {}
    for b in blds:
        if lc(b["PREQ0"]) == "disable" or lc(b["FROM"]) not in NONE:
            continue
        bcells.setdefault((b["CAT"], b["GRID_X"], b["GRID_Y"]), []).append(b["NAME"])
    for key, names in bcells.items():
        if len(set(names)) > 1:
            issues.add(f"build-menu collision {key}: {sorted(set(names))}")

    # command panel is 5 x 4 (interface.xml num_x_slots=5, num_y_slots=4); build menus too
    for u in active_units:
        if int(u["GRID_X"] or 0) > 4 or int(u["GRID_Y"] or 0) > 3:
            issues.add(f"unit {u['NAME']} off the 5x4 panel at ({u['GRID_X']},{u['GRID_Y']})")
    for t in techs:
        if lc(t["PREQ0"]) != "disable" and (int(t["GRID_X"] or 0) > 4 or int(t["GRID_Y"] or 0) > 3):
            issues.add(f"tech {t['NAME']} off the 5x4 panel at ({t['GRID_X']},{t['GRID_Y']})")
    for b in blds:
        if lc(b["PREQ0"]) != "disable" and (int(b["GRID_X"] or 0) > 4 or int(b["GRID_Y"] or 0) > 3):
            issues.add(f"building {b['NAME']} off the build menu at ({b['GRID_X']},{b['GRID_Y']})")
    # row 1 under a row-0 unit that can upgrade is where its upgrade button goes
    upg_cols = {(lc(u["WHERE"]), u["GRID_X"]) for u in active_units
                if u["GRID_Y"] == "0" and lc(u["JUMP"]) not in NONE}
    for u in active_units:
        if u["GRID_Y"] == "1" and (lc(u["WHERE"]), u["GRID_X"]) in upg_cols:
            issues.add(f"unit {u['NAME']} sits on an upgrade-button slot ({u['WHERE']} {u['GRID_X']},1)")
    for t in techs:
        if t["GRID_Y"] == "1" and (lc(t["WHERE"]), t["GRID_X"]) in upg_cols:
            issues.add(f"tech {t['NAME']} sits on an upgrade-button slot ({t['WHERE']} {t['GRID_X']},1)")
    # every active unit graph needs a DEFAULT style (fallback for all nations) and sounds
    snd = set(re.findall(r"^  <([A-Z0-9_]+)>", load("soundtypes.xml", overlay), re.M))
    ugnames = set(re.findall(r'<UNIT name="([^"]+)"', ugfx))
    for u in active_units:
        g = u["GRAPH"]
        if not any(n.startswith(g + "-DEFAULT-") for n in ugnames):
            issues.add(f"unit {u['NAME']}: no {g}-DEFAULT graphics")
        if g not in snd:
            issues.add(f"unit {u['NAME']}: no sound section {g}")

    # upgrade-line cycles
    for u in units:
        seen, cur = set(), u["NAME"]
        while True:
            nxt = next((x["FROM"] for x in units if x["NAME"] == cur), "none")
            if lc(nxt) in NONE:
                break
            if nxt in seen:
                issues.add(f"FROM cycle through {nxt}")
                break
            seen.add(nxt); cur = nxt

    # typename hash collisions (same hash, different text)
    hh = {}
    for h, s in re.findall(r'<STRING hash="(\d+)"[^>]*>([^<]*)</STRING>', typenames):
        hh.setdefault(h, set()).add(s)
    for h, ss in hh.items():
        if len(ss) > 1:
            issues.add(f"typenames hash {h} used by {sorted(ss)}")
    return issues

# Reviewed and accepted: each mirrors a quirk vanilla already has.
ACCEPTED = {
    # Catapult Ship line (Classical-Enlightenment) and Carrier (Modern+) never coexist; vanilla's
    # Bomb Vessel/Carrier share the same slot the same way.
    "grid collision in dock at (2,0): Aircraft Carrier / Catapult Ship",
    # German graft of the Field General inherits vanilla German General's missing name/help/sound.
    "unit Field General: display name 'General german' not in typenames",
    "unit Field General: no help entry GENERALGERMAN",
    "unit Field General: no sound section GENERALGERMAN",
    # No hashed "Air Tanker" string exists; shown as plain text like vanilla's "General german".
    "unit Air Tanker: display name 'Air Tanker' not in typenames",
}

if __name__ == "__main__":
    base = check(None)
    mod = check(MOD)
    new = sorted(mod - base - ACCEPTED)
    fixed = sorted(base - mod)
    print(f"vanilla quirks (ignored): {len(base)}")
    print(f"problems introduced by the mod: {len(new)}")
    for i in new:
        print("  NEW  ", i)
    if fixed:
        print(f"vanilla quirks no longer present: {len(fixed)}")
        for i in fixed[:15]:
            print("  gone ", i)
    sys.exit(1 if new else 0)
