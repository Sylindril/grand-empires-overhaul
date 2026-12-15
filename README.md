# Grand Empires Overhaul

A data mod for **Rise of Nations: Extended Edition** (Steam), made for single-player games against the AI: bigger maps, higher population, more generals, new units, buildings and maps.

- Steam Workshop: https://steamcommunity.com/sharedfiles/filedetails/?id=3854558090
- This repository holds only the build scripts. It contains **no game files**: `build_mod.py` reads the original data from your own installed copy of the game and writes the mod from it.

## Features

- **Maps:** larger map sizes (Empire +20%, World +50%, The Entire World +100%, experimental). New maps Gold Rush, Thousand Islands, River Empires (two huge rivers) and Oil Sands, which replace Southwest Mesa, East Indies, African Watering Hole and Great Sahara. Warring States starts are shielded by mountains, cliffs and forests. Himalayas is unchanged.
- **Population:** choices from 150 to 1500 in steps of 150. 6 farms per city, no Armageddon.
- **Economy:** all buildings and wonders cost 50% less. Air defense costs about a third and its price rises more slowly. Owning the Pyramids gives +6 cities (about 15 in total). Indian War Elephants are 30% cheaper.
- **Generals:** the Fort's General provides supply. Asian general lines at the Fort (Genghis Khan, Kublai Khan, Shi Huangdi, Wu Di, Takauji, Chandragupta). Hero lines at the Bastille (Alexander > Napoleon, Darius > Kutuzov, Porus > Blücher, Ptolemy > Wellington, Antipater > Archduke Charles).
- **Buildings:** Bastille, Tower of London, Lighthouse, Courtyard Fountain, Washington Monument, Lenin Statue.
- **Navy and air:** Catapult Ship > Bomb Vessel, a third Dock row (Galleon, Ship of the Line, Ironclad, Patrol Boat, Nuclear Missile Sub), Mi-24 Hind gunship (Information Age), an experimental Air Tanker (a hovering base for 10 planes). The AI builds Aircraft Carriers.
- **Technologies:** unused engine bonuses switched on and attached to existing techs (faster troops, buildings and research, tower range, map reveal with Supercomputers).

## Playing it

1. Subscribe on the Workshop, or build it yourself (below).
2. In the game: Tools & Extras > Mods. Enable only Grand Empires Overhaul. Population and gameplay mods (Advanced Gameplay, AI Builds Aircraft Carriers and so on) conflict with it.
3. Once per PC, with the game closed, run these from the mod folder (`<game>\mods\Grand Empires Overhaul\`, or the Workshop copy):
   - `Apply 4GB Patch.bat` lets the 32-bit game use 4 GB of memory instead of 2 GB. Needed for big maps and high population. Run it again after a game update.
   - `Install Maps.bat` installs the new maps, because mods can't replace map files. The originals are backed up, and `Restore Original Maps.bat` puts them back.
4. After a crash, `Crash Report.bat` writes `RoN-crash-report.txt` to the Desktop.

## Building from source

Needs Python 3 and the game installed through Steam. Any Steam library works; set `RON_GAME_DIR` to override.

```
python build_mod.py      # writes <game>\mods\Grand Empires Overhaul\
python validate_mod.py   # must report "problems introduced by the mod: 0"
```

`python publish_mod.py --note "..."` builds, validates and uploads to the Workshop item via SteamCMD. It needs a one-time `Steam Login (once).bat` on each PC and only works for the item's owner.

## Credits

Includes the one-line fix from the "AI Builds Aircraft Carriers" Workshop mod. Rise of Nations is © Microsoft; this is a fan mod.
