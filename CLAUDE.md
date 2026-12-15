# Grand Empires Overhaul: notes for Claude

A data mod for Rise of Nations: Extended Edition (Steam app 287450). The player plays single-player against the AI and is not a modder, so explain things in plain game terms. They test on their gaming PC. That is where this clone is meant to be used, so you can build and they can play straight away.

## Files

- `build_mod.py` is the source of truth. It reads vanilla `<game>\Data\*.xml` and the map files and writes the complete mod to `<game>\mods\Grand Empires Overhaul\`. Never edit the output; change the script and rebuild. A rebuild replaces `Data\` and `mapstyles\` and keeps `_publishinfo.txt`.
- `validate_mod.py` checks vanilla and vanilla+mod and prints only the problems the mod introduces. It must say `problems introduced by the mod: 0`. The `ACCEPTED` set lists reviewed quirks.
- `ron_paths.py` finds the game in any Steam library. `RON_GAME_DIR` overrides it.
- Player tools, which the build copies into the mod folder:
  - `Apply-4GB-Patch.ps1/.bat`: sets the Large Address Aware flag on riseofnations.exe and keeps `riseofnations.exe.pre4gb.bak`.
  - `Install-Maps.ps1` + `Install Maps.bat` / `Restore Original Maps.bat`.
  - `Crash-Report.ps1/.bat`.
- `publish_mod.py`, `Publish Mod.bat`, `Steam Login (once).bat`: upload to Workshop item 3854558090 through SteamCMD. SteamCMD is downloaded into `tools\` (git-ignored). `publish_config.json` holds the Steam account name and is git-ignored. Never commit credentials. The password and Steam Guard code are typed only into SteamCMD.

## Iteration loop

1. Edit `build_mod.py`.
2. Run `python build_mod.py`, then `python validate_mod.py`. Fix anything new.
3. If maps changed, install them (game closed): `powershell -NoProfile -ExecutionPolicy Bypass -File "<game>\mods\Grand Empires Overhaul\Install-Maps.ps1"`. Mods cannot override `mapstyles\`; the installer copies into `<game>\mapstyles` and backs the originals up in `<game>\mapstyles_original_backup`. The build reads originals from that backup when it exists.
4. The player restarts the game and tests. Only the LOCAL "Grand Empires Overhaul" should be enabled in Tools & Extras > Mods. The Workshop subscription has the same name and must be disabled, along with every other mod. `build_mod.py` prints a warning when the setup is wrong. An extra enabled mod once made all the new units vanish.
5. Commit and push so the other PC stays in sync. Publish to the Workshop only when the player asks.

## Engine facts (learned the hard way)

**Entry counts**
- The exe requires EXACT entry counts: 364 unit types, 129 building types, tech types, crafts, tech bonuses, tribes. Adding one crashes at startup ("Number of techtypes..."). Never append entries. Reuse donor slots instead: Conquer the World (CTW)-only units no script references, and the House0-2 decoration slots. New tech effects go onto existing techs. `validate_mod.py` checks the counts.
- Unused engine bonuses sit in rules.xml with `preq0="disable"`. `BONUS_WIRING` attaches them to techs. Bonus #14 "caravans shoot back" was removed as a crash suspect: Caravans have ATTACK 0 and no attack animation.

**Command panels**
- Command panels and build menus are 5 columns x 4 rows. Units go in row 0, and row 1 holds their upgrade buttons. GRID_X 5 is off-screen.

**Names and art**
- Display names (typenames) are looked up by a hash whose function is unknown. Reuse a text the game already hashed somewhere (scenario XML counts) and copy its hash.
- CTW units carry GRAFT links. Set GRAFT to none when enabling them for all tribes, or they REPLACE mainline units.
- The CTW buildings BASTILLE, TOWEROFLONDON and LIGHTHOUSE use Library placeholder art, so the build clones real BUILD blocks for them.
- Animation names resolve case-insensitively; vanilla has about 160 case-only mismatches. "PorusGeneral walk" vs "Walk" is fine.

**Units, techs and limits**
- A unit with FROM pointing at a patriot (The Despot/Monarch/Comrade/CEO/Senator), with no JUMP, joins that patriot's family and inherits its abilities. This is how generals get supply, but it is not confirmed in game.
- Unit FLAGS:

  | Letter | Meaning |
  |---|---|
  | f | hovers like a helicopter |
  | h | no research needed |
  | j | available with the prerequisite |
  | c | the AI builds very few |
  | v | fires while moving |
  | 1 | government hero that respawns |

- OBJ_MASK letters:

  | Letter | Meaning |
  |---|---|
  | J | holds aircraft |
  | L | large |
  | X | explosive |
  | U | armor-piercing |
  | 3 | air |
  | T | tank |
  | G | gun |
  | Z | detects stealth |
  | 1 | can't upgrade to this |

- Tech AGE is the 0-indexed age in which a tech becomes researchable:

  | AGE | Age |
  |---|---|
  | 0 | Ancient |
  | 1 | Classical |
  | 2 | Medieval |
  | 3 | Gunpowder |
  | 4 | Enlightenment |
  | 5 | Industrial |
  | 6 | Modern |
  | 7 | Information |

  An age-up tech sits in the age before it: "Industrial Age" has AGE 4. Units are gated with `PREQ0` set to the age tech's name, for example "Information Age".
- Hardcoded limits:
  - one wonder per city;
  - the base city limit per Civic tech (it is +1 per Civic);
  - the Indian no-cost-increase power;
  - at most 8 players.
- What the data can change:
  - the city limit through `PYRAMIDS_CITY_LIMIT`;
  - `INDIANS_ELEPHANT_COST`.
- Map styles are a fixed list of 23 in the exe, each with its own MapGen code. Map file names are hashed internal_strings. Brand-new map entries are impossible; a new map must replace an existing slot.
- The exe is 32-bit, so 4 GB is the ceiling with the Large Address Aware patch. The patch has to be reapplied after Steam updates the game.

## Crash diagnosis

- `Crash Report.bat` writes `RoN-crash-report.txt` to the Desktop. It contains:
  - the 4GB patch status and whether the maps are installed;
  - the enabled mods;
  - Windows Application event 1000 entries (module, code, offset);
  - the game's `exception_log.txt`.
- Exception codes: `80000003` is a game assertion (usually a data error). `c0000005` is an access violation.
- `riseofnations.exe` has ImageBase 0x400000, so VA = 0x400000 + offset. Disassemble with `objdump -d -M intel --start-address=... --stop-address=...` (MinGW binutils) or `dumpbin /disasm`. Strings near the function usually identify it. WER dumps go to `%LOCALAPPDATA%\CrashDumps`.
- History, 2026-12-14: the gaming PC crashed in the mid-game Information Age while the player built troops during a 30-minute peace. The 4GB patch had NOT been applied yet.

  | Crash | Where | Reading |
  |---|---|---|
  | `c0000005` at `509bec` | graphics renderer | NULL from an unchecked `malloc(0x30)` at VA 0x906a1e |
  | `c0000005` at `2b5318` | map-grid cell lookup | |
  | `dxgi.dll` x2 | graphics driver layer | |

  The likely cause is running out of the 2 GB address space. The patch has since been applied. Awaiting a retest.

## Design decisions (the player chose these; don't undo them without asking)

**Scope**
- Built on the plain base game, not Advanced Gameplay.
- The "AI Builds Aircraft Carriers" fix is merged in (Aircraft Carrier CARRY 0, with MAX_AIRCRAFT_PER_CARRIER raised to 10).

**Economy and population**
- Global building discount of 50% (BUILD_COST_FACTOR), wonders included. No extra wonder discount.
- Population choices 150-1500 in steps of 150.
- City limit of about 15 via the Pyramids +6.
- Indian War Elephants 30% cheaper.
- Air defense much cheaper, with a slower price ramp.

**Air and generals**
- Aircraft: the player rejected the Harrier, an invented bomber line and fighter-bombers ("just have the existing aircraft"). They accepted the Mi-24 Hind (Information Age only) and the Air Tanker (hovers and refuels up to 10 planes; experimental).
- Generals give supply. The Asian lines are at the Fort and the hero lines at the Bastille (`PATRIOT_LINES`, `ASIAN_LINES`).

**Maps**
- Himalayas stays as it is.
- River Empires = two huge rivers, in the AFRICA slot (the player chose that slot over Australian Outback).
- Warring States starts are shielded from the enemy.
- A "Frozen Frontier" map idea is waiting for the player to pick a slot.

## Not yet confirmed in game

- map sizes above 140;
- the 14-entry population list and extra map-size entries in game setup;
- supply inheritance through FROM;
- the Bastille panel;
- the Dock row-2 units;
- CTW hero abilities outside the campaign;
- the Air Tanker refuelling;
- whether the crashes are gone with the 4GB patch.
