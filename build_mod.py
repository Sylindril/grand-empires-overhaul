"""
Grand Empires Overhaul - build script for Rise of Nations: Extended Edition.

Reads the untouched game files from the Steam install, applies every change
below, and writes a complete mod to  <game>/mods/Grand Empires Overhaul/.
The original game files are never modified. Re-run any time to rebuild
(only the mod's Data folder is replaced; Workshop publish info is kept).

Files are handled as latin-1 with original line endings so bytes we don't
touch are preserved exactly.

Engine facts this relies on (see validate_mod.py for the checks):
- Building command panels are 5 columns x 4 rows (interface.xml num_x_slots=5).
  Units sit in row 0, their upgrade button appears in row 1 under them.
- Display names are looked up by a hash of the text; the hash function is
  unknown, so every new name reuses a text the game already hashed somewhere.
- A unit that is FROM a patriot (The Despot/Monarch/Comrade...) is in that
  patriot's family: that is how heroes inherit supply etc. (same trick as AG6).
"""
import os, re, shutil, glob, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ron_paths import find_game  # noqa: E402

GAME = find_game()              # any Steam library; override with RON_GAME_DIR
VAN = os.path.join(GAME, "Data")
MOD_NAME = "Grand Empires Overhaul"
OUT = os.path.join(GAME, "mods", MOD_NAME)
OUT_DATA = os.path.join(OUT, "Data")
HERE = os.path.dirname(os.path.abspath(__file__))
ALL_TRIBES = "1" * 24

def rd(name):
    with open(os.path.join(VAN, name), encoding="latin-1", newline="") as f:
        return f.read()

def wr(name, text):
    os.makedirs(OUT_DATA, exist_ok=True)
    with open(os.path.join(OUT_DATA, name), "w", encoding="latin-1", newline="") as f:
        f.write(text)

def nl_of(text):
    return "\r\n" if "\r\n" in text else "\n"

# ---------------------------------------------------------------- block helpers
def get(block, tag):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", block, re.S)
    return m.group(1) if m else None

def setf(block, tag, value):
    pat = rf"(<{tag}>).*?(</{tag}>)"
    empty = rf"<{tag}\s*/>"
    if len(re.findall(pat, block, re.S)) == 0 and len(re.findall(empty, block)) == 1:
        return re.sub(empty, lambda m: f"<{tag}>{value}</{tag}>", block, count=1)
    if len(re.findall(pat, block, re.S)) != 1:
        raise RuntimeError(f"field {tag} not found exactly once in block {get(block,'NAME')}")
    return re.sub(pat, lambda m: m.group(1) + value + m.group(2), block, count=1, flags=re.S)

def setmany(block, fields):
    for k, v in fields.items():
        block = setf(block, k, v)
    return block

def edit_blocks(text, tag, match, fields, expect=None):
    count = 0
    def repl(m):
        nonlocal count
        b = m.group(0)
        if match(b):
            count += 1
            return setmany(b, fields)
        return b
    text = re.sub(rf"<{tag}>.*?</{tag}>", repl, text, flags=re.S)
    if (expect is not None and count != expect) or count == 0:
        raise RuntimeError(f"{tag} edit matched {count}, expected {expect}: {fields}")
    return text

def find_block(text, tag, match):
    found = [m.group(0) for m in re.finditer(rf"<{tag}>.*?</{tag}>", text, re.S) if match(m.group(0))]
    if len(found) != 1:
        raise RuntimeError(f"find_block {tag}: {len(found)} matches")
    return found[0]

def append_blocks(text, closing_tag, blocks):
    nl = nl_of(text)
    idx = text.rindex(closing_tag)
    return text[:idx] + "".join("  " + b + nl + nl for b in blocks) + text[idx:]

by_name = lambda n: (lambda b: get(b, "NAME") == n)
by_name_graph = lambda n, g: (lambda b: get(b, "NAME") == n and get(b, "GRAPH") == g)

def scale_cost(cost, factor):
    """'20f/20t' * 0.6 -> '12f/12t' (never below 1)."""
    out = []
    for part in cost.split("/"):
        m = re.fullmatch(r"(\d+)([a-z]+)", part.strip())
        if not m:
            return cost
        out.append(f"{max(1, round(int(m.group(1)) * factor))}{m.group(2)}")
    return "/".join(out)

# ---------------------------------------------------------------- string hashes
_HASHES = None
def string_hashes():
    """text -> hash, from every hashed string the game itself wrote (only texts
    that always carry the same hash, i.e. a true hash of the text)."""
    global _HASHES
    if _HASHES is None:
        seen = {}
        files = glob.glob(os.path.join(GAME, "**", "*.xml"), recursive=True)
        for f in files:
            if os.path.normcase(OUT) in os.path.normcase(f) or "translated_strings" in f:
                continue
            try:
                s = open(f, encoding="latin-1").read()
            except OSError:
                continue
            for h, txt in re.findall(r'hash="(\d+)"[^>]*>([^<]*)<', s):
                seen.setdefault(txt, set()).add(h)
        _HASHES = {s: next(iter(h)) for s, h in seen.items() if len(h) == 1}
    return _HASHES

# ============================================================== DESIGN TABLES
# Population setup choices (finer steps).
POP_CHOICES = [str(n) for n in range(150, 1501, 150)]   # 150, 300, ... 1500
# Pop cap reached at each Military-tech level (vanilla 25..200); the setup choice caps it.
POP_CAP_LEVELS = [75, 150, 250, 400, 600, 850, 1150, 1500]

# Hero generals at the Bastille: (column, inherited patriot, line, role)
PATRIOT_LINES = [
    (0, "The Monarch", ("Alexander", "Napoleon"), "Conqueror"),
    (1, "The Comrade", ("Darius", "General Kutosov"), "Warlord"),
    (2, "The Despot", ("Porus", "General Blucher"), "Marshal"),
    (3, "The CEO", ("Ptolemy", "Wellington"), "Strategist"),
    (4, "The Senator", ("Antipater", "Archduke Charles"), "Statesman"),
]
# Asian generals at the Fort: (column, patriot, role, [(name, new graph or None, age prereq)])
ASIAN_LINES = [
    (2, "The Monarch", "Khan", [("Spitamenes", None, "Mathematics"),
                                ("Genghis Khan", "GENGHISKHAN", "Medieval Age"),
                                ("Kublai Khan", "KUBLAIKHAN", "Gunpowder Age")]),
    (3, "The Comrade", "Dynasty", [("Emperor Shi Huangdi", "SHIHUANGDI", "Mathematics"),
                                   ("Emperor Wu Di", "WUDI", "Medieval Age"),
                                   ("Shogun Takauji Ashikaga", "TAKAUJI", "Gunpowder Age")]),
    (4, "The Despot", "Maurya", [("Chandragupta Maurya", None, "Mathematics")]),
]
PATRIOT_ROLE = {
    "The Monarch": "supply, siege and mounted-combat bonuses (The King)",
    "The Comrade": "supply, +attack/+armor combat bonus and faster assimilation (The Comrade)",
    "The Despot": "supply, line-of-sight and plunder bonuses (The Despot)",
    "The CEO": "defense, +range, +line-of-sight and healing (The CEO)",
    "The Senator": "healing, bribing and building-defense bonuses (The Senator)",
}
# New unit graphics = copies of existing art: new graph -> (source graph, only this style, sound source)
UNIT_ART = {
    "GENGHISKHAN": ("GENERAL", "ASIAN", "GENERAL"),
    "KUBLAIKHAN": ("GENERAL", "ASIAN", "GENERAL"),
    "SHIHUANGDI": ("GENERAL", "ASIAN", "GENERAL"),
    "WUDI": ("GENERAL", "ASIAN", "GENERAL"),
    "TAKAUJI": ("GENERAL", "ASIAN", "GENERAL"),
    "HINDGUNSHIP": ("HIND", None, "ATTACKHELICOPTER"),
    "AIRTANKER": ("STRATEGICBOMBER", None, "STRATEGICBOMBER"),
}
# Placeholder building art (it was the Library picture) -> real art copies.
BUILDING_ART = {"BASTILLE": "FORTRESS", "TOWEROFLONDON": "KEEP", "LIGHTHOUSE": "LOOKOUT"}

# Heavy gunship: Airbase column 3 (4th button), Information Age only, standalone (no upgrades).
GUNSHIP = {"NAME": "Mi-24 Hind", "TYPENAME": "Mi-24 Hind", "GRAPH": "HINDGUNSHIP",
           "OBJ_MASK": "XU3TGZ", "FLAGS": "fhv", "WHERE": "Airbase", "GRID_X": "3", "GRID_Y": "0",
           "PREQ0": "Information Age", "PREQ1": "none", "FROM": "none", "JUMP": "disable",
           "GRAFT": "none", "TRIBE_MASK": "1" * 24,
           "ATTACK": "35", "HITS": "350", "ARMOR": "4", "RANGE": "1-8rng", "SPLASH": "2",
           "MOVES": "65", "POP": "2", "COST": "14g/14o", "SUPPORT": "3o/3g support"}
    # vanilla Attack Helicopter: 20 attack, 130 HP, armor 1, range 1-7, no splash, 9g/9o

# EXPERIMENTAL air tanker = a flying aircraft carrier: hovers indefinitely (helicopter 'f'
# behaviour) and "holds air" (OBJ_MASK J + CARRY) like the Aircraft Carrier, so planes rebased
# to it return to it to refuel. Capacity is the global carrier cap (raised 7 -> 10, = 1 Airbase).
# No hashed "Air Tanker" string exists; the name shows as plain text (vanilla's German General
# also has no typenames entry).
AIR_TANKER = {"NAME": "Air Tanker", "TYPENAME": "Air Tanker", "GRAPH": "AIRTANKER",
              "OBJ_MASK": "3JL", "FLAGS": "fhc", "WHERE": "Airbase", "GRID_X": "4", "GRID_Y": "0",
              "PREQ0": "Modern Age", "PREQ1": "none", "FROM": "none", "JUMP": "disable",
              "GRAFT": "none", "TRIBE_MASK": "1" * 24, "ATTACK": "0", "RANGE": "0-0rng",
              "SPLASH": "0", "HITS": "450", "ARMOR": "3", "MOVES": "45", "LOS": "14", "POP": "2",
              "CARRY": "10", "COST": "12g/15o", "SUPPORT": "5o/5g support"}
MAX_AIRCRAFT_PER_CARRIER = 10   # vanilla 7

# Special ships: Dock row 2 (free row), standalone so no upgrade buttons are needed.
SPECIAL_SHIPS = [
    ("Galleon", 0, {"PREQ0": "Gunpowder Age", "FLAGS": "hzg"}),
    ("Ship of the Line", 1, {"FLAGS": "hzg"}),
    ("Ironclad", 2, {"PREQ0": "Industrial Age", "FLAGS": "hgvz", "ATTACK": "34", "HITS": "360",
                     "ARMOR": "7", "RANGE": "0-12rng", "COST": "8m/6o", "SUPPORT": "2m support"}),
    ("Patrol Boat", 3, {"FLAGS": "hvg", "ATTACK": "24", "HITS": "260", "RANGE": "0-13rng", "COST": "6m/4o"}),
    ("Nuclear Missile Sub", 4, {"FLAGS": "huo", "OBJ_MASK": "XBNZU", "ATTACK": "90", "HITS": "300",
                                "RANGE": "0-22rng", "RECHARGE": "80", "SPLASH": "2", "COST": "8o/10g"}),
]

# The game requires EXACT entry counts in techrules (NUM_TECHTYPES), unitrules (NUM_UNITTYPES),
# buildingrules (NUM_BUILDTYPES), craftrules and rules.xml tech bonuses. So nothing is ever
# appended: new things take over unused slots (the same slots AG6 reuses).

# Dormant engine bonuses (PREQ "disable") are attached to existing techs instead of new ones.
# bonus index: (text check, existing tech that now also grants it)
BONUS_WIRING = {
    8: ("Entire map revealed", "Supercomputers"),
    # 14 "Caravans can shoot back" removed: Caravans have ATTACK 0 and no attack animation,
    # prime suspect for the Gunpowder-age (Mercantilism) crash the user hit.
    103: ("Buildings created 25% faster", "Engineering"),
    104: ("Research conducted 25% faster", "Scientific Method"),
    105: ("Troops created 25% faster", "Conscription"),
    107: ("Tower and Fort range", "Fortification"),
    108: ("Tower and Fort range", "Bombardment"),
    109: ("Tower and Fort range", "Strategic Reserves"),
}
# Unused unit slots -> new units: new name -> (donor NAME regex, donor GRAPH, occurrence)
# Donors are campaign-only entries that no campaign script references.
UNIT_SLOTS = {
    "Field General": (r"Advisor Fouch.*", "FOUCHE", 0),
    "Mi-24 Hind": (r"General", "GENERALCTWE", 0),
    "Air Tanker": (r"General", "GENERALCTWW", 0),
    "Emperor Shi Huangdi": (r"Guerilla Fighters", "INFANTRY", 0),
    "Emperor Wu Di": (r"Guerilla Fighters", "INFANTRY", 1),
    "Shogun Takauji Ashikaga": (r"Guerilla Fighters", "INFANTRY", 2),
    "Genghis Khan": (r"Harrier Jet", "ADVFIGHTER", 0),
    "Kublai Khan": (r"Fur Trapper", "MERCHANTDUTCH", 0),
}
# Unused building slots (city decoration variants) -> new buildings.
BUILDING_SLOTS = {"Bastille": ("House", "HOUSE0", 0), "Tower of London": ("House", "HOUSE1", 0),
                  "Lighthouse": ("House", "HOUSE2", 0)}
# Air defense: much cheaper and ramps (gets pricier per copy) much more slowly.
# Buildings are also halved by the global BUILD_COST_FACTOR; units are not.
AA_BUILDINGS = {"Air Defense Gun": "4t/4m", "Radar Air Defense": "4t/4m", "SAM Installation": "4t/4m"}
AA_BUILDING_RAMP = "6"          # vanilla 25 timber + 25 metal per existing copy
AA_UNITS = {"Anti-Aircraft Gun", "Anti-Aircraft Battery", "Anti-Aircraft Missile"}
AA_UNIT_COST, AA_UNIT_RAMP = "3g/3f", "5g/5f support"   # vanilla 8g/8f, 20g/20f support
# City limit: base limit is hardcoded (one per Civic tech, ~9 max); the Pyramids bonus is data.
PYRAMIDS_CITY_BONUS = 6         # vanilla +1  -> owner of the Pyramids reaches ~15 cities
INDIAN_ELEPHANT_DISCOUNT = 30   # vanilla 15% cheaper

# ============================================================== RULES.XML
def build_rules():
    t = rd("rules.xml")
    nl = nl_of(t)

    def const(tag, new_attrs):
        nonlocal t
        pat = rf"<{tag} [^>]*/>"
        if len(re.findall(pat, t)) != 1:
            raise RuntimeError(f"constant {tag} not unique")
        t = re.sub(pat, f"<{tag} {new_attrs}/>", t)

    const("BUILD_COST_FACTOR", 'value="5 resources"')
    const("BUILDING_TAXES", 'value="3 bonus wealth (per building in village/city)"')
    const("POP_CAP", " ".join(f'entry{i}="{v}"' for i, v in enumerate(POP_CAP_LEVELS[:-1]))
          + f' entry7="{POP_CAP_LEVELS[-1]} pop cap"')
    const("MAX_POP_LIMIT", f'value="{POP_CAP_LEVELS[-1]} pop cap"')
    const("FARMS_PER_CITY_BASE", 'value="6"')
    const("EGYPTIAN_FARMS_PER_CITY_BASE", 'value="8"')
    const("ARMAGEDDON", 'value="400 nukes"')
    const("MAX_AIRCRAFT_PER_CARRIER", f'value="{MAX_AIRCRAFT_PER_CARRIER}"')
    const("PYRAMIDS_CITY_LIMIT", f'value="{PYRAMIDS_CITY_BONUS} cities"')
    const("INDIANS_ELEPHANT_COST", f'value="{INDIAN_ELEPHANT_DISCOUNT}% (percent cheaper)"')

    pop_old = re.search(r'<CATEGORIES id="poplimits".*?</CATEGORIES>', t, re.S).group(0)
    cats = "".join(f'    <CATEGORY name="{v}">{nl}      <DATA>{v}</DATA>{nl}    </CATEGORY>{nl}' for v in POP_CHOICES)
    t = t.replace(pop_old, f'<CATEGORIES id="poplimits" title="Population:">{nl}{cats}  </CATEGORIES>')

    anchor = re.search(r'(<CATEGORY name="Big Huge" key="Big Huge" desc="Big Huge">.*?</CATEGORY>)', t, re.S)
    new_sizes = "".join(
        f'{nl}    <CATEGORY name="{n}" key="{n}" desc="{n}">{nl}      <DATA>{d}</DATA>{nl}    </CATEGORY>'
        for n, d in [("Empire", 120), ("World", 150), ("The Entire World", 200)])
    t = t[:anchor.end()] + new_sizes + t[anchor.end():]

    tb_start, tb_end = t.index("<TECHBONUSES"), t.index("</TECHBONUSES>")
    tb = t[tb_start:tb_end]
    bonuses = list(re.finditer(r"<BONUS>.*?</BONUS>", tb, re.S))
    for idx in sorted(BONUS_WIRING, reverse=True):
        desc_part, tech = BONUS_WIRING[idx]
        m = bonuses[idx]
        if desc_part not in m.group(0):
            raise RuntimeError(f"bonus {idx} is not '{desc_part}'")
        b2 = re.sub(r'<PREQ preq0="[^"]*"/>', f'<PREQ preq0="{tech}"/>', m.group(0), count=1)
        tb = tb[:m.start()] + b2 + tb[m.end():]
    t = t[:tb_start] + tb + t[tb_end:]
    wr("rules.xml", t)

# ============================================================== SLOT REUSE
def replace_slots(t, tag, slots, new_blocks):
    """Swap donor blocks for new ones in place, so the entry count never changes.
    slots: {new_name: (donor NAME regex, donor GRAPH, occurrence)}; new_blocks: {new_name: block}"""
    if set(slots) != set(new_blocks):
        raise RuntimeError(f"slot/new block mismatch: {set(slots) ^ set(new_blocks)}")
    seen, done = {}, set()
    def repl(m):
        b = m.group(0)
        name, graph = get(b, "NAME") or "", get(b, "GRAPH") or ""
        keys = {(dn, dg) for dn, dg, _ in slots.values() if graph == dg and re.fullmatch(dn, name)}
        if not keys:
            return b
        k = next(iter(keys))
        seen[k] = seen.get(k, -1) + 1
        for new, (dn, dg, occ) in slots.items():
            if (dn, dg) == k and occ == seen[k] and new not in done:
                done.add(new)
                return new_blocks[new]
        return b
    before = len(re.findall(rf"<{tag}>", t))
    t = re.sub(rf"<{tag}>.*?</{tag}>", repl, t, flags=re.S)
    if done != set(slots):
        raise RuntimeError(f"donor slots not found for {set(slots) - done}")
    if len(re.findall(rf"<{tag}>", t)) != before:
        raise RuntimeError(f"{tag} count changed")
    return t

# ============================================================== UNITRULES.XML
def hero_line(t, column, patriot, members, where, costs, new_blocks, template):
    """members: [(name, new_graph_or_None, preq0)]; builds/edits an upgrade line."""
    for i, (name, graph, preq0) in enumerate(members):
        first, last = i == 0, i == len(members) - 1
        fields = {"WHERE": where, "FROM": patriot if first else members[i - 1][0],
                  "JUMP": "disable" if last else members[i + 1][0],
                  "FLAGS": "lmhjcb" if first else "lmjcb", "PREQ0": preq0, "PREQ1": "none",
                  "COST": costs[i], "TRIBE_MASK": ALL_TRIBES, "GRID_X": str(column), "GRID_Y": "0",
                  "GRAFT": "none"}
        if graph:   # brand-new unit cloned from the hero template
            mask = "MCP1" if first else "MCP"
            new_blocks[name] = setmany(template, dict(fields, NAME=name, TYPENAME=name, GRAPH=graph,
                                                     OBJ_MASK=mask, MANA="2000", HITS="500"))
        else:
            b = find_block(t, "UNIT", by_name(name))
            mask = get(b, "OBJ_MASK")
            mask = mask if first else mask.replace("1", "")
            t = edit_blocks(t, "UNIT", by_name(name), dict(fields, OBJ_MASK=mask), expect=1)
    return t

def build_units():
    t = rd("unitrules.xml")
    new_blocks = {}
    hero_template = find_block(t, "UNIT", by_name("Alexander"))
    new_blocks["Air Tanker"] = setmany(find_block(t, "UNIT", by_name_graph("Helicopter", "HELICOPTER")), AIR_TANKER)
    new_blocks["Mi-24 Hind"] = setmany(find_block(t, "UNIT", by_name_graph("Attack Helicopter", "HIND")), GUNSHIP)

    # Generals: Fort General -> "Field General" (shown as General), family of The Despot = supply.
    # (One block for every nation; Germans lose their unique General look.)
    gen_main = find_block(t, "UNIT", by_name_graph("General", "GENERAL"))
    t = edit_blocks(t, "UNIT", by_name("General"), {"WHERE": "None"}, expect=4)
    new_blocks["Field General"] = setmany(gen_main, {"NAME": "Field General", "TYPENAME": "General",
        "FROM": "The Despot", "FLAGS": "lmhjcb", "OBJ_MASK": "MCP1", "TRIBE_MASK": ALL_TRIBES})

    # Hero generals at the Bastille.
    for x, patriot, (h1, h2), role in PATRIOT_LINES:
        t = hero_line(t, x, patriot, [(h1, None, "Mathematics"), (h2, None, "Gunpowder Age")],
                      "Bastille", ["12m/12g", "15m/15g"], new_blocks, hero_template)
    # Asian generals at the Fort.
    for x, patriot, role, members in ASIAN_LINES:
        t = hero_line(t, x, patriot, members, "Fort", ["12m/12g", "14m/14g", "16m/16g"],
                      new_blocks, hero_template)

    # Navy: Catapult Ship starts the bombard-ship line in the Classical Age.
    t = edit_blocks(t, "UNIT", by_name("Catapult Ship"), {
        "WHERE": "Dock", "GRID_X": "2", "GRID_Y": "0", "FLAGS": "h", "PREQ0": "Classical Age",
        "FROM": "none", "JUMP": "Bomb Vessel", "TRIBE_MASK": ALL_TRIBES, "GRAFT": "none",
        "ATTACK": "22", "HITS": "160", "RANGE": "4-15rng", "COST": "6t/6m"}, expect=1)
    t = edit_blocks(t, "UNIT", by_name_graph("Bomb Vessel", "BOMBARDSHIP"),
                    {"FROM": "Catapult Ship", "FLAGS": "j"}, expect=1)
    for name, x, f in SPECIAL_SHIPS:
        f = dict(f, WHERE="Dock", GRID_X=str(x), GRID_Y="2", FROM="none", JUMP="disable",
                 TRIBE_MASK=ALL_TRIBES, GRAFT="none")
        t = edit_blocks(t, "UNIT", by_name(name), f, expect=1)

    # Let the AI build Aircraft Carriers (same one-line fix as the "AI Builds Aircraft Carriers"
    # Workshop mod): the AI skips units with CARRY > 0. Plane capacity comes from
    # MAX_AIRCRAFT_PER_CARRIER, not CARRY, so carriers still hold their planes.
    t = edit_blocks(t, "UNIT", by_name("Aircraft Carrier"), {"CARRY": "0"}, expect=1)

    # Air defense units (Siege Factory): much cheaper, slow ramp.
    t = edit_blocks(t, "UNIT", lambda b: get(b, "NAME") in AA_UNITS,
                    {"COST": AA_UNIT_COST, "SUPPORT": AA_UNIT_RAMP})


    t = replace_slots(t, "UNIT", UNIT_SLOTS, new_blocks)
    wr("unitrules.xml", t)

# ============================================================== GRAPHICS + SOUNDS
def clone_graphics(t, tag, src, dst, only_style=None, replace_existing=False):
    pat = re.compile(r'[ \t]*<%s name="(%s-[^"]*)"[^>]*?(?:/>|>.*?</%s>)[ \t]*\r?\n'
                     % (tag, re.escape(src), tag), re.S)
    if replace_existing:
        t = re.sub(r'[ \t]*<%s name="%s-[^"]*"[^>]*?(?:/>|>.*?</%s>)[ \t]*\r?\n'
                   % (tag, re.escape(dst), tag), "", t, flags=re.S)
    matches = list(pat.finditer(t))
    clones = []
    for m in matches:
        parts = m.group(1).split("-")
        if only_style and parts[1] != only_style:
            continue
        if only_style:
            parts[1] = "DEFAULT"
        new_name = "-".join([dst] + parts[1:])
        clones.append(m.group(0).replace(f'name="{m.group(1)}"', f'name="{new_name}"', 1))
    if not clones:
        raise RuntimeError(f"no {tag} graphics for {src} (style {only_style})")
    end = matches[-1].end()
    return t[:end] + "".join(clones) + t[end:]

def clone_sound(t, src, dst):
    if re.search(rf"^  <{dst}>", t, re.M):
        return t
    m = re.search(rf"^  <{src}>\r?\n.*?^  </{src}>\r?\n", t, re.S | re.M)
    if not m:
        raise RuntimeError(f"no sound section {src}")
    block = m.group(0).replace(f"<{src}>", f"<{dst}>", 1).replace(f"</{src}>", f"</{dst}>", 1)
    idx = t.rindex("</ROOT>")
    return t[:idx] + block + t[idx:]

def build_graphics():
    ug = rd("unit_graphics.xml")
    snd = rd("soundtypes.xml")
    for dst, (src, style, sound_src) in UNIT_ART.items():
        ug = clone_graphics(ug, "UNIT", src, dst, only_style=style)
        snd = clone_sound(snd, sound_src, dst)
    wr("unit_graphics.xml", ug)
    bg = rd("building_graphics.xml")
    for dst, src in BUILDING_ART.items():
        bg = clone_graphics(bg, "BUILD", src, dst, replace_existing=True)
        snd = clone_sound(snd, src, dst)
    wr("building_graphics.xml", bg)
    wr("soundtypes.xml", snd)

# ============================================================== BUILDINGRULES.XML
def build_buildings():
    t = rd("buildingrules.xml")
    fort = find_block(t, "BUILDING", by_name("Fort"))
    fortress = find_block(t, "BUILDING", by_name("Fortress"))
    keep = find_block(t, "BUILDING", by_name("Keep"))
    lookout = find_block(t, "BUILDING", by_name("Observation Post"))
    tex = lambda b: {k: get(b, k) for k in ("TEX_ID", "TEX_COL", "TEX_ROW")}

    bastille = setmany(fort, dict({
        "NAME": "Bastille", "TYPENAME": "Bastille", "GRAPH": "BASTILLE", "BUILD_FLAGS": "ean",
        "PREQ0": "Classical Age", "PREQ1": "none", "PREQ2": "none", "FROM": "none",
        "COST": "8g/12m", "HITS": "2500", "GRID_X": "4", "GRID_Y": "1"}, **tex(fortress)))
    tower_london = setmany(keep, dict({
        "NAME": "Tower of London", "TYPENAME": "Tower of London", "GRAPH": "TOWEROFLONDON",
        "BUILD_FLAGS": "ean", "PREQ0": "Medieval Age", "PREQ1": "none", "PREQ2": "none",
        "FROM": "none", "COST": "8g/10m", "HITS": "2200", "ARMOR": "6",
        "GARRISON_MAX": "15", "GRID_X": "0", "GRID_Y": "2"}, **tex(keep)))
    lighthouse = setmany(lookout, dict({
        "NAME": "Lighthouse", "TYPENAME": "Lighthouse", "GRAPH": "LIGHTHOUSE",
        "BUILD_FLAGS": "ean", "PREQ0": "Classical Age", "PREQ1": "none", "PREQ2": "none",
        "FROM": "none", "COST": "6t/4g", "LOS": "30", "GRID_X": "1", "GRID_Y": "2"}, **tex(lookout)))

    t = edit_blocks(t, "BUILDING", by_name("Courtyard Fountain"),
                    {"PREQ0": "Classical Age", "GRID_X": "2", "GRID_Y": "3"}, expect=1)
    for name, cost in AA_BUILDINGS.items():
        t = edit_blocks(t, "BUILDING", by_name(name), {"COST": cost,
                        "SUPPORTVALUE0": AA_BUILDING_RAMP, "SUPPORTVALUE1": AA_BUILDING_RAMP}, expect=1)
    t = edit_blocks(t, "BUILDING", by_name("Washington Monument"),
                    {"PREQ0": "Enlightenment Age", "BUILD_FLAGS": "aj", "CAT": "E",
                     "COST": "4g/3m", "GRID_X": "4", "GRID_Y": "1"}, expect=1)
    t = edit_blocks(t, "BUILDING", by_name("Lenin Statue"),
                    {"PREQ0": "Industrial Age", "BUILD_FLAGS": "aj", "CAT": "E",
                     "COST": "4g/3m", "GRID_X": "4", "GRID_Y": "2"}, expect=1)

    # Wonders: no per-wonder change; they get the same global 50% as every building.
    t = replace_slots(t, "BUILDING", BUILDING_SLOTS,
                      {"Bastille": bastille, "Tower of London": tower_london, "Lighthouse": lighthouse})
    wr("buildingrules.xml", t)

# ============================================================== TYPENAMES.XML
def build_typenames():
    t = rd("typenames.xml")
    nl = nl_of(t)
    hashes = string_hashes()
    def add(section_close, names):
        nonlocal t
        lines = ""
        for name in names:
            if f">{name}</STRING>" in t:
                continue
            if name not in hashes:
                raise RuntimeError(f"no known hash for {name!r}")
            lines += f'\t\t<STRING hash="{hashes[name]}" needed="1">{name}</STRING>{nl}'
        idx = t.index(section_close)
        prefix = "" if t[:idx].endswith(("\n", "\t")) else nl
        t = t[:idx] + prefix + lines + t[idx:]
    unit_names = [n for _, _, _, members in ASIAN_LINES for n, g, _ in members if g]
    add("</UNITS>", unit_names + [GUNSHIP["NAME"]])
    wr("typenames.xml", t)

# ============================================================== HELP.XML
def build_help():
    t = rd("help.xml")
    nl = nl_of(t)

    def append_to_entry(graph, bullets):
        nonlocal t
        m = re.search(rf'(<ENTRY name="{graph}">\s*<STRING>)(.*?)(</STRING>)', t, re.S)
        if not m:
            raise RuntimeError(f"help entry {graph} missing")
        t = t[:m.end(2)] + "".join(f"<BULLET/>{b}" for b in bullets) + t[m.end(2):]

    def new_entries(entries, before):
        nonlocal t
        block = ""
        for g, bullets in entries.items():
            if f'<ENTRY name="{g}">' in t:
                append_to_entry(g, bullets)
                continue
            text = "".join(f"<BULLET/>{b}" for b in bullets)
            block += f'\t\t<ENTRY name="{g}">{nl}\t\t\t<STRING>{text}</STRING>{nl}\t\t</ENTRY>{nl}'
        idx = t.index(before)
        t = t[:idx] + block + t[idx:]

    append_to_entry("GENERAL", ["GRAND EMPIRES: This General also SUPPLIES nearby troops like a Supply Wagon (no attrition in enemy land), plus The Despot's line-of-sight and plunder bonuses."])
    graph_of = {}
    for b in re.findall(r"<UNIT>.*?</UNIT>", rd("unitrules.xml"), re.S):
        graph_of.setdefault(get(b, "NAME"), get(b, "GRAPH"))
    for x, patriot, (h1, h2), role in PATRIOT_LINES:
        for h, age in ((h1, "Classical-Medieval"), (h2, "Gunpowder onward")):
            append_to_entry(graph_of[h], [f"GRAND EMPIRES - {role} general ({age}), trained at the Bastille. Has all General abilities plus {PATRIOT_ROLE[patriot]}."])
    unit_entries = {}
    for x, patriot, role, members in ASIAN_LINES:
        for name, graph, preq in members:
            text = f"GRAND EMPIRES - {role} general, trained at the Fort. Has all General abilities plus {PATRIOT_ROLE[patriot]}."
            if graph:
                unit_entries[graph] = [f"{name}: a great Asian commander.", text]
            else:
                append_to_entry(graph_of[name], [text])
    unit_entries["AIRTANKER"] = [
        "Air Tanker (Modern Age): a flying forward base. It hovers over any spot on the map indefinitely.",
        "Rebase up to 10 aircraft to it (select planes, right-click the tanker): they refuel and rearm here instead of flying home to an Airbase.",
        "Unarmed - escort it with fighters and keep it away from anti-aircraft."]
    unit_entries["HINDGUNSHIP"] = [
        "Heavy assault gunship (Information Age): a flying tank. Very tough and armored, its rocket barrages splash across infantry and light vehicles.",
        "Expensive and takes 2 population. Anti-aircraft guns and fighters are its counter."]
    new_entries(unit_entries, '\t\t<ENTRY name="NAPOLEON">')
    new_entries({
        "BASTILLE": ["Fortified war academy. Trains hero generals: Conqueror, Warlord, Marshal, Strategist and Statesman lines.",
                     "Defends itself like a Fort (does not expand borders)."],
        "TOWEROFLONDON": ["Massive stone keep with heavy armor and room for 15 garrisoned troops.",
                          "Strong standalone defensive strongpoint; can be built outside cities."],
        "LIGHTHOUSE": ["Coastal watchtower with a huge line of sight. Spot fleets and raiders early.",
                       "Can be built outside cities."],
        "COURTYARDFOUNTAIN": ["Small wonder (1 wonder point), available from the Classical Age."],
        "WASHINGTONMONUMENT": ["Civic monument (one per city). Like every building in a city, it pays extra wealth."],
        "LENINSTATUE": ["Civic monument (one per city). Like every building in a city, it pays extra wealth."],
    }, '\t\t<ENTRY name="FORT">')
    wr("help.xml", t)

# ============================================================== EXTRAS
README = """Grand Empires Overhaul  (built by build_mod.py)
================================================
Enable ONLY this mod (plus map/scenario-only mods) in the in-game Mods menu.
Turn off: Advanced Gameplay 5.0/6.0, 2000 Limit Population, Population Limit Increase,
AI Builds Aircraft Carriers - they replace the same files and will conflict.

ON A NEW PC (game closed), double-click in this folder:
  "Apply 4GB Patch.bat"  - lets the game use 4 GB of memory (big maps, high pop).
  "Install Maps.bat"     - installs the new maps (mods can't replace map files).
Run both again after a Steam update of the game; run Install Maps after each mod update.
"Restore Original Maps.bat" puts the original maps back.
AFTER A CRASH: double-click "Crash Report.bat" - it saves RoN-crash-report.txt on the Desktop.

WHAT'S IN IT
- Map sizes: Empire (+20%), World (+50%), The Entire World (+100%, experimental).
- Population choices 150-1500 in steps of 150; 6 farms per city; no Armageddon.
- All buildings AND wonders cost 50% less. Buildings in cities pay +3 wealth each.
- Air defense: AA Gun / Radar Air Defense / SAM buildings and AA units (Siege Factory)
  cost about a third and get pricier per copy about 4x more slowly.
- City limit: owning the PYRAMIDS gives +6 cities (instead of +1) -> about 15 cities.
  (The base limit per Civic tech is hardcoded in the game.)
- Indians: War Elephants 30% cheaper (was 15%); their no-cost-increase building power
  stacks with the global 50% discount.
- Generals: the Fort's General provides SUPPLY.
- Fort: Asian general lines - Khan (Spitamenes > Genghis Khan > Kublai Khan),
  Dynasty (Emperor Shi Huangdi > Emperor Wu Di > Shogun Takauji Ashikaga),
  Maurya (Chandragupta Maurya).
- Bastille (Military menu): hero lines - Conqueror (Alexander > Napoleon), Warlord
  (Darius > Kutuzov), Marshal (Porus > Blucher), Strategist (Ptolemy > Wellington),
  Statesman (Antipater > Archduke Charles).
- New buildings: Tower of London, Lighthouse, Courtyard Fountain (mini wonder),
  Washington Monument, Lenin Statue.
- Navy: Catapult Ship (Classical, upgrades to Bomb Vessel); Dock third row:
  Galleon, Ship of the Line, Ironclad, Patrol Boat, Nuclear Missile Sub.
- Maps (replacing 4 map types; Himalayas untouched): Gold Rush (was Southwest Mesa),
  Thousand Islands (was East Indies), River Empires - two huge rivers across the map (was African Watering Hole),
  Oil Sands (was Great Sahara). Warring States: every start shielded by mountains,
  cliffs and forests.
- AI now builds Aircraft Carriers (replaces the 'AI Builds Aircraft Carriers' mod).
- Air: Mi-24 Hind heavy gunship (Information Age only); EXPERIMENTAL Air Tanker (Modern Age):
  a hovering flying base for up to 10 planes (Aircraft Carriers now also hold 10).
- Hidden engine bonuses switched on and attached to existing techs:
  Conscription: troops built 25% faster.  Engineering: buildings built 25% faster.
  Scientific Method: research 25% faster.
  Fortification / Bombardment / Strategic Reserves: Tower range too (not just Forts).
  Supercomputers: reveals the entire map including enemy units.
"""
WORKSHOP_DESCRIPTION = (
    "Grand Empires Overhaul - bigger, longer single-player games.\n\n"
    "- Bigger map sizes: Empire (+20%), World (+50%), The Entire World (+100%, experimental)\n"
    "- Population up to 1500 (setup choices every 150)\n"
    "- All buildings and wonders 50% cheaper; much cheaper air defense\n"
    "- Generals provide supply; hero generals at the new Bastille; Asian generals "
    "(Genghis Khan, Kublai Khan, Shi Huangdi, Wu Di, Takauji, Chandragupta) at the Fort\n"
    "- New ships: Catapult Ship, Galleon, Ship of the Line, Ironclad, Patrol Boat, Nuclear Missile Sub\n"
    "- Mi-24 Hind heavy gunship; experimental Air Tanker (hovering base for 10 planes)\n"
    "- New buildings: Bastille, Tower of London, Lighthouse, Courtyard Fountain, monuments\n"
    "- Hidden engine bonuses unlocked on existing techs; Pyramids give +6 city limit\n"
    "- The AI builds Aircraft Carriers (includes the 'AI Builds Aircraft Carriers' fix - turn that mod off)\n"
    "- New maps: Gold Rush, Thousand Islands, River Empires, Oil Sands (replace Southwest Mesa, "
    "East Indies, African Watering Hole, Great Sahara); Warring States starts shielded by natural walls\n\n"
    "Turn off other mods that change rules/units (Advanced Gameplay, population mods). "
    "Once per PC, run 'Apply 4GB Patch.bat' (for big maps) and 'Install Maps.bat' (the new maps) "
    "from the mod folder; 'Restore Original Maps.bat' undoes the maps.")
PUBLISH_INFO = ("Visibility=Private\r\nDescription=Grand Empires Overhaul: huge maps, 1500 pop, "
                "supply generals, hero and Asian generals, new ships, gunship, air tanker, buildings and techs.\r\n")

# ============================================================== MAPS
# Map types are a fixed list in the game's code (NUM_MAP_STYLES), so new maps REPLACE the
# generator settings (mapstyles/*.xml) of existing ones; the menu label and tooltip change,
# the internal key stays. Himalayas is deliberately left alone.
MAPDIR = os.path.join(GAME, "mapstyles")
# "Install Maps.bat" moves the game's original map files here; always build from originals.
MAP_BACKUP = os.path.join(GAME, "mapstyles_original_backup")
OUT_MAPS = os.path.join(OUT, "mapstyles")

def rd_map(name):
    src = os.path.join(MAP_BACKUP, name)
    if not os.path.exists(src):
        src = os.path.join(MAPDIR, name)
    with open(src, encoding="latin-1", newline="") as f:
        return f.read()

def section(t, tag):
    m = re.search(rf"^  <{tag}>.*?^  </{tag}>", t, re.S | re.M)
    return m.group(0) if m else None

def set_section(t, tag, new):
    old = section(t, tag)
    if old:
        return t.replace(old, new, 1)
    idx = t.rindex("</ROOT>")
    return t[:idx] + new + nl_of(t) + t[idx:]

def scale_attr(t, attr, factor, where=None, minimum=1):
    """Multiply the leading number of attr="N ..." (keeps 'SCALE' etc.) in self-closing tags."""
    def tag_repl(m):
        tag = m.group(0)
        if where and not where(tag):
            return tag
        return re.sub(rf'\b{attr}="(\d+)([^"]*)"',
                      lambda a: f'{attr}="{max(minimum, round(int(a.group(1)) * factor))}{a.group(2)}"', tag)
    return re.sub(r"<[A-Z_]+ [^>]*/>", tag_repl, t)

def set_attr(t, attr, value, where):
    return re.sub(r"<[A-Z_]+ [^>]*/>", lambda m: re.sub(rf'\b{attr}="[^"]*"', f'{attr}="{value}"', m.group(0))
                  if where(m.group(0)) else m.group(0), t)

def set_tileset(t, chances):
    nl = nl_of(t)
    ts = (f"    <TILESET>{nl}" + "".join(f'      <TILECHANCE type="{k}" chance="{v}"/>{nl}' for k, v in chances)
          + "    </TILESET>")
    mp = section(t, "MAP")
    if "<TILESET>" in mp:
        mp2 = re.sub(r"[ \t]*<TILESET>.*?</TILESET>", lambda m: ts, mp, count=1, flags=re.S)
    else:
        mp2 = mp.replace("  </MAP>", ts + nl + "  </MAP>")
    return t.replace(mp, mp2, 1)

def resources_with_rares(weights):
    """default RESOURCES, with the rare-resource pool re-weighted (a name listed N times is N x as likely)."""
    base = section(rd_map("default.xml"), "RESOURCES")
    valid = set(re.findall(r'<RARE name="([^"]+)"', base))
    for n, _ in weights:
        if n not in valid:
            raise RuntimeError(f"unknown rare resource {n}")
    nl = nl_of(base)
    rares = "".join(f'        <RARE name="{n}"/>{nl}' for n, w in weights for _ in range(w))
    m = re.search(r"(<LAND_0>.*?<RARE_RESOURCES>)(.*?)(</RARE_RESOURCES>)", base, re.S)
    return base[:m.end(1)] + nl + rares + "      " + base[m.start(3):]

def default_goodies():
    return section(rd_map("default.xml"), "GOODIES")

RARE_COMMON = ["Bison", "Horses", "Dye", "Papyrus", "Wine", "Cotton", "Silk", "Furs", "Citrus", "Relics",
               "Peacocks", "Obsidian", "Marble", "Sulphur", "Salt", "Spice", "Sugar", "Rubber", "Tobacco",
               "Titanium", "Uranium", "Aluminum", "Coal", "Wool", "Copper", "Amber", "Silver", "Diamonds", "Gems"]
def weighted(extra):
    w = {n: 1 for n in RARE_COMMON}
    w.update(extra)
    return list(w.items())

def buffer_groups(nl):
    """Natural walls around every player's start: mountains, an outward cliff line and forest belts."""
    common = ('cent_keep_away="0" cent_stay_near="0" corner_keep_away="0" corner_stay_near="0" '
              'edge_keep_away="0" edge_stay_near="0"')
    return (
        f'    <GROUPENTRY type="mountains" comment="GE buffer" chance="100" grouping="31" min_clumps="2" max_clumps="3" pattern="player" min_size="2" max_size="2" city_keep_away="10" city_stay_near="15" mount_space="3" forest_space="0" rock_space="0" coast_space="1" {common}/>{nl}'
        f'    <GROUPENTRY type="cliffs" comment="GE buffer" chance="100" grouping="32" min_clumps="1" max_clumps="2" pattern="player" min_size="2" max_size="4" city_keep_away="9" city_stay_near="13" mount_space="1" forest_space="1" rock_space="1" coast_space="0" {common} cliff_face="1"/>{nl}'
        f'    <GROUPENTRY type="trees" comment="GE buffer" chance="100" grouping="33" min_clumps="3" max_clumps="4" pattern="player" min_size="8" max_size="14" city_keep_away="9" city_stay_near="16" mount_space="1" forest_space="1" rock_space="0" coast_space="1" {common}/>{nl}')

MAP_LABELS = {  # rules.xml map menu: old label -> new label (key unchanged)
    "#ICON94Southwest Mesa": "#ICON94Gold Rush",
    "#ICON102East Indies": "#ICON102Thousand Islands",
    "#ICON95African Watering Hole": "#ICON95River Empires",
    "#ICON91Great Sahara": "#ICON91Oil Sands",
}
MAP_HELP = {    # help.xml map tooltip: start of old text -> new text
    "{SOUTHWEST MESA}:": "GOLD RUSH: Wild-west mesas packed with ruins and rare treasure - silver, gems and diamonds. Explore fast and grab it before your rivals!",
    "{EAST INDIES}:": "THOUSAND ISLANDS: A tropical archipelago teeming with fish, whales and oil, with treasure on every island. Rule the waves and the skies.",
    "{AFRICAN WATERING HOLE}:": "RIVER EMPIRES: Two huge rivers cut across the whole map, splitting fertile temperate land rich in food. Hold the crossings - or rule the rivers with your navy.",
    "{GREAT SAHARA}:": "OIL SANDS: Burning desert with almost no forests but vast oil fields and industrial resources. Race to the Industrial and Modern ages.",
}

def build_maps():
    os.makedirs(OUT_MAPS, exist_ok=True)
    maps = {}
    nl = "\r\n"

    # Gold Rush (Southwest Mesa slot): keep the mesas, add treasure.
    t = rd_map("SOUTHWESTMESA.xml")
    t = set_section(t, "BONUSES", scale_attr(section(t, "BONUSES"), "numrare", 2.5))
    t = set_section(t, "GOODIES", scale_attr(default_goodies(), "numrare", 3))
    t = set_section(t, "RESOURCES", resources_with_rares(weighted(
        {"Silver": 5, "Diamonds": 4, "Gems": 4, "Copper": 3, "Amber": 3, "Relics": 2})))
    t = set_tileset(t, [("sw_desert", 40), ("dirty", 30), ("autumn", 30)])
    maps["SOUTHWESTMESA.xml"] = t

    # Thousand Islands (East Indies slot): fish, whales, oil and treasure.
    t = rd_map("EASTINDIES.xml")
    t = set_section(t, "FISH", scale_attr(section(t, "FISH"), "numrare", 2))
    tg = section(t, "TERRAIN_GROUPS")
    rocks = lambda tag: 'type="rocks"' in tag
    tg = set_attr(set_attr(tg, "min_oil", "2", rocks), "max_oil", "3", rocks)
    t = set_section(t, "TERRAIN_GROUPS", tg)
    t = set_section(t, "BONUSES", scale_attr(section(t, "BONUSES"), "numrare", 1.5))
    t = set_section(t, "GOODIES", scale_attr(section(t, "GOODIES") or default_goodies(), "numrare", 1.5))
    t = set_tileset(t, [("tropical", 35), ("tropical_wet", 25), ("jungle", 25), ("sw_desert", 15)])
    maps["EASTINDIES.xml"] = t

    # River Empires (African Watering Hole slot): TWO HUGE RIVERS that cut across the whole map
    # (exactly 2, all wide, long and fairly straight; the engine picks their direction),
    # on fertile temperate land with food rares.
    t = rd_map("OLDWORLD.xml")
    t = set_section(t, "RIVERLIST",
        f"  <RIVERLIST>{nl}"
        f'    <RIVER start_range="2" end_range="2" river_length="110 SCALE" river_min_length="40 SCALE" river_valley="10 SCALE" river_wide="100" river_med="0" river_twist="25" river_flags="11"/>{nl}'
        f"  </RIVERLIST>")
    trees = lambda tag: 'type="trees"' in tag
    tg = section(t, "TERRAIN_GROUPS")
    tg = scale_attr(scale_attr(tg, "min_clumps", 1.3, trees), "max_clumps", 1.3, trees)
    t = set_section(t, "TERRAIN_GROUPS", tg)
    t = set_section(t, "BONUSES", scale_attr(section(t, "BONUSES"), "numrare", 1.5))
    t = set_section(t, "RESOURCES", resources_with_rares(weighted(
        {"Wine": 4, "Citrus": 4, "Sugar": 4, "Spice": 3, "Salt": 3, "Bison": 3, "Wool": 2})))
    t = set_tileset(t, [("autumn", 25), ("early_autumn", 20), ("dirty_2", 20), ("m_steppe", 20), ("tropical", 15)])
    maps["AFRICA.xml"] = t

    # Oil Sands (Great Sahara slot): few forests, oil everywhere, industrial rares.
    t = rd_map("SAHARA.xml")
    tg = section(t, "TERRAIN_GROUPS")
    tg = scale_attr(scale_attr(tg, "min_clumps", 0.35, trees), "max_clumps", 0.35, trees)
    tg = scale_attr(scale_attr(tg, "min_clumps", 1.5, rocks), "max_clumps", 1.5, rocks)
    tg = set_attr(set_attr(tg, "min_oil", "3", rocks), "max_oil", "5", rocks)
    t = set_section(t, "TERRAIN_GROUPS", tg)
    late = lambda tag: 'type="Late"' in tag
    t = set_section(t, "BONUSES", scale_attr(section(t, "BONUSES"), "numrare", 2.5, late))
    t = set_section(t, "RESOURCES", resources_with_rares(weighted(
        {"Sulphur": 4, "Coal": 4, "Uranium": 3, "Aluminum": 3, "Titanium": 3, "Rubber": 2, "Copper": 2})))
    maps["SAHARA.xml"] = t

    # Warring States: same map, but natural walls around every start.
    t = rd_map("WARRINGSTATES.xml")
    tg = section(t, "TERRAIN_GROUPS")
    first = tg.index("<GROUPENTRY")
    line_start = tg.rindex("\n", 0, first) + 1
    tg = tg[:line_start] + buffer_groups(nl_of(t)) + tg[line_start:]
    t = set_section(t, "TERRAIN_GROUPS", tg)
    maps["WARRINGSTATES.xml"] = t

    import xml.etree.ElementTree as ET
    for name, text in maps.items():
        ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))      # must stay valid XML
        with open(os.path.join(OUT_MAPS, name), "w", encoding="latin-1", newline="") as f:
            f.write(text)

    # Menu labels and tooltips.
    p = os.path.join(OUT_DATA, "rules.xml")
    r = open(p, encoding="latin-1", newline="").read()
    for old, new in MAP_LABELS.items():
        if f'name="{old}"' not in r:
            raise RuntimeError(f"map label {old} not found")
        r = r.replace(f'name="{old}"', f'name="{new}"', 1)
    wr("rules.xml", r)
    p = os.path.join(OUT_DATA, "help.xml")
    h = open(p, encoding="latin-1", newline="").read()
    for start, text in MAP_HELP.items():
        m = re.search(re.escape(start) + r".*?(?=</STRING>)", h, re.S)
        if not m:
            raise RuntimeError(f"map help {start} not found")
        h = h[:m.start()] + text + nl_of(h) + h[m.end():]
    m = re.search(r"\{WARRING STATES\}:.*?(?=</STRING>)", h, re.S)
    h = h[:m.end()].rstrip() + " Every start is shielded by mountains, cliffs and forests." + nl_of(h) + h[m.end():]
    wr("help.xml", h)
    return sorted(maps)

def write_extras():
    with open(os.path.join(OUT, "README.txt"), "w", encoding="utf-8") as f:
        f.write(README)
    for tool in ("Apply-4GB-Patch.ps1", "Apply 4GB Patch.bat",
                 "Install-Maps.ps1", "Install Maps.bat", "Restore Original Maps.bat",
                 "Crash-Report.ps1", "Crash Report.bat"):
        shutil.copy(os.path.join(HERE, tool), os.path.join(OUT, tool))
    pub = os.path.join(OUT, "_publishinfo.txt")
    if not os.path.exists(pub):           # never overwrite: the game keeps Workshop info here
        with open(pub, "w", encoding="utf-16-le", newline="") as f:
            f.write(PUBLISH_INFO)

def check_enabled_mods():
    """Warn when the game would load something besides this build: a second copy of this mod
    (e.g. the Workshop subscription next to the local build) or another enabled mod."""
    path = os.path.join(GAME, "mods", "mod-status.txt")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-16-le", errors="replace") as f:
        rows = [re.match(r'\s*\d+\s+"(.*)"\s+(\d+)\s+(\w+)\s+(\w+)', line) for line in f]
    enabled = [(m.group(1), m.group(2), "local" if m.group(4) == "Yes" else "Workshop")
               for m in rows if m and m.group(3) == "Yes"]
    if not enabled:
        print("NOTE: no mod is enabled yet - enable the local 'Grand Empires Overhaul' in "
              "Tools & Extras > Mods.")
        return
    local_on = any(n == MOD_NAME and kind == "local" for n, _, kind in enabled)
    others = [e for e in enabled if not (e[0] == MOD_NAME and e[2] == "local")]
    if not local_on:
        print(f"WARNING: the local '{MOD_NAME}' (this build) is not enabled in Tools & Extras > Mods.")
    if others:
        print("WARNING: other enabled mods can override this build (disable them while testing):")
        for name, prio, kind in others:
            print(f"   {name}  (priority {prio}, {kind} copy)")

def main():
    if os.path.isdir(OUT_DATA):
        shutil.rmtree(OUT_DATA)
    build_rules()
    build_units()
    build_graphics()
    build_buildings()
    build_typenames()
    build_help()
    if os.path.isdir(OUT_MAPS):
        shutil.rmtree(OUT_MAPS)
    built_maps = build_maps()
    write_extras()
    print("Built", OUT)
    for n in sorted(os.listdir(OUT_DATA)):
        print("  Data/" + n, os.path.getsize(os.path.join(OUT_DATA, n)))
    for n in built_maps:
        print("  mapstyles/" + n, os.path.getsize(os.path.join(OUT_MAPS, n)))
    if built_maps:
        print("Maps only take effect after running 'Install Maps.bat' from the mod folder.")
    check_enabled_mods()

if __name__ == "__main__":
    main()
