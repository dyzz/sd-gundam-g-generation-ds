<p align="center">
  <img src="figs/readme/banner-en.png" alt="SD Gundam G Generation DS in English: title, story, attack setup and battle" width="880">
</p>

<p align="center"><b>SD Gundam G Generation DS — English and Chinese translation patches for the 2005 Nintendo DS game.</b></p>

<p align="center">
  English · <a href="README.zh-Hans.md">简体中文</a>
</p>

<p align="center">
  <a href="https://sdgds.dreamquest.club/en/">Website</a> ·
  <a href="https://sdgds.dreamquest.club/en/tools/patch/">Patch in your browser</a> ·
  <a href="https://github.com/dyzz/sd-gundam-g-generation-ds/releases">Releases</a> ·
  <a href="https://sdgds.dreamquest.club/en/guide/">Guide</a> ·
  <a href="https://sdgds.dreamquest.club/en/story/">Story</a> ·
  <a href="https://sdgds.dreamquest.club/en/library/people/">Library</a> ·
  <a href="https://sdgds.dreamquest.club/en/tools/save/">Save editor</a>
</p>

Four complete translations of *SD Gundam G Generation DS* (SDガンダム GGENERATION DS, Bandai,
2005): English, Simplified Chinese, and Traditional Chinese in Taiwan and Hong Kong wording. Each
edition is a patch for the Japanese cartridge. Every line a player reads is translated, the menus
and labels drawn as pictures are redrawn, and more than twenty bugs of the original are fixed.

> **Requires your own Japanese ROM.** Neither this repository nor the downloads contain any game
> data. The patches apply to the unpatched Japanese cartridge (game code ASGJ): 33,554,432 bytes,
> CRC32 `F0EF3C40`, SHA-1 `12443b91297a57bcd2ace8da989c26ae635a79fd`.

| Four editions | Patch in the browser | Original bug fixes | Cheat menu |
| --- | --- | --- | --- |
| EN · 简体 · 繁體（台灣）· 繁體（香港） | Nothing is uploaded; or use any xdelta tool | More than 20, freezes and crashes included | Off by default, three pages in Settings |

## In game

All images are screenshots of the English edition running in melonDS.

### Story and the map

![Story dialogue, unit commands, ID commands, START menu with the Guide, and stage info](figs/readme/en-map.png)

All 101 stages are translated, with every line of the story, the briefings and the battle
dialogue. English is set in a proportional pixel font fitted to the game's own text grid, and
every page is reflowed to the window instead of following the Japanese line breaks.

### Battle

![Squad orders, weapon and ID select, battle dialogue and quotes](figs/readme/en-battle.png)

Pilot, unit and weapon names use the common English names, shortened only where a box is too
narrow. Attack quotes, cut-ins and the ID command descriptions are translated in full.

### Base and MS development

![Base menu, briefing, search, lists, squads, save and settings](figs/readme/en-base.png)

![Hangar tabs and the development tree](figs/readme/en-msdev.png)

Every BackStage screen, tab and button is redrawn in English: the hangar's six tabs, the
development tree, the organize lists, the save screen and settings.

### Extras

![Extras menu, pilot and unit profiles, EV gallery](figs/readme/en-gallery.png)

The profiles of all 274 characters and 239 units, the 54 EV scenes and the series names.

Kept in Japanese on purpose: the BGM titles in the sound menu, the brush-lettered attack names in
a few battle animations, and the copyright line on the title screen.

### Guide, dialogue log, saves and cheats

![The in-game guide, the dialogue log, nine save slots and the three cheat pages](figs/readme/en-features.png)

Added by the patch; see [Changes from the original game](#changes-from-the-original-game).

## Changes from the original game

The same in all four editions.

**Bug fixes**

- Repair counts can no longer exceed what you can pay, so supply points never go negative.
- Dispose no longer sells units that are in a detached squad.
- Search enemies no longer wrap around to level 50.
- When a Special Exercise is replayed, the enemy aces are set to your current level again and start awakened.
- Parts cannot be dismantled when that part is already at 99.
- The faction switch in stage 20A no longer mixes allies and enemies in one squad (the original
  could freeze when ships recovered units).
- Clearing the final stage no longer turns a pilot back: Kamille keeps his Hyper version, Jerid his
  awakened one.
- On load, hangar units with an ID past the unit table are removed (such a save crashed the
  original on entering the base).
- Clearing a stage no longer loses pilots: Dee Triel after 13A, Shani and Matsunaga after 06SP, and Leila
  late in route A when a cheat brought her in. After 11B Zero no longer falls back to his version from
  before Leila persuaded him.
- Treize destroying the Turn X or Kai destroying Gihren in a counterattack, Yazan attacking Kamille,
  Domon being attacked, and eleven more battle conversations now count whichever side attacks first.
- Zechs's event battle in 10SP no longer plays a wrong animation or freezes.
- The pilot skill that adds 15% to the hit rate of indirect attacks now works.
- After an indirect attack sinks a ship with units aboard, allies and enemies no longer end up on the
  same hex.
- A 10% capture rate is no longer shown as 0%.
- The enemy AI judges by the real maximum HP when to use its repair commands, and no longer picks the
  wrong weapon in its first normal attack after an indirect one.
- When the enemy makes an indirect attack, each side regenerates HP once (the attacker did so once and
  again for every target squad, the defenders never).
- After an indirect attack on several squads, levels gained on the earlier ones are shown as well.
- An upgraded unit that a joining pilot brings raises the one you already own (Strike Rouge in 21B).
- After loading a suspend save, seals and move locks end in the right side's phase.
- Zabine leaves the team when he turns traitor in SP4 and meets you in SP5 as the enemy's version, as he
  already did when the save after the stage was loaded.
- Kincade and Tobia after SP4 and Harry after 17A get their joining level at once when you play straight
  on, not one stage later.
- X5A: the turn condition of the event that brings the Gundam X holds from turn 2 on, not only on turn 2
  (the other one, Garrod below 66% HP, is unchanged).
- X6B: the victory and defeat conditions always change for the duel with Master Asia.
- 21B and 24B: scenes written for a team with Domon, which never appeared, now play when he is with you.
- Rezin's own unit recognizes her as its pilot.
- When the enemy attacks and you back out of the confirm screen after picking an ID command that keeps the enemy
  from acting, the enemy gets its weapons back (the SP came back, but the enemy still could not attack).
- 11A: Chara Soon's squad has its third Gaza-D, which its squad table lists but which never appeared.
- English edition: loading a route B clear save no longer freezes in Murrue's closing scene, and the staff
  credits of the endings are readable (their lines piled up and also garbled the save screen that follows).

**Rules**

- Special Game and the Extras menu are open on the title screen from the start, without a cleared
  save (the original needs one). Started this way, it counts route A as
  cleared once, so the choice that leads to stage 07B appears after stage 06.
- SP stages appear after one Search battle instead of three or four.
- The Eternal carries 6 units, like every other ship (was 2).
- Capturing the Turn X no longer needs a pilot at level 30.
- Norma's Imperator joins in grey and turns pink again, as it was as the boss, once it is upgraded
  twice (it stayed grey).
- “Show ally battle animations” is available from the first playthrough, and loading a save keeps
  your choice.

**Story fast-forward**

- Hold R+A during a story scene: it plays at four times the speed and the dialogue turns its own
  pages. Let go and it returns to normal. It works in the EV gallery too.

**Double game speed**

- Game Speed on the Config screen: x1 (default) or x2. At x2, battle animations, unit moves, enemy turns, story
  scenes and menus all run twice as fast, with music and sound effects as usual. It is saved with the game.
  Holding R+A in a story scene still gives four times the speed.
- Files open faster too, which shortens the loading pauses at x1 as well.

**Skip battle animations**

- Press START or B during a battle animation to go straight to the damage, EXP and tension count. Hold it to
  skip an indirect attack with several targets.

**Why a capture is not possible**

- When an enemy is ready to be captured but the story rules it out, or the stage's 40 captures are used up,
  Capture is listed in grey; choose it to read the reason.

**Patch version on the title screen**

- In the lower right corner of the touch screen.

**In-game guide**

- The map’s START menu has a fifth item, Guide. Its first page lists what the current stage offers:
  route conditions, hidden characters, awakenings and the story events that give EXP or an EV entry.
  It follows your save: the route you are on, SP mode and New Game+, what is already done and what can
  no longer be done. L/R switch to the second page, your progress on every hidden character and unit.
  Left/Right turn the page, B closes.

**Speaker name size** (Chinese editions)

- Settings has a row for the names above dialogue and battle quotes: large (12 px on a wider plate, the
  default) or small (the Japanese 8 px plate). It is kept in your save.

**Dialogue log** (all editions)

- Press SELECT during story dialogue to read back the last 128 lines: Up/Down scroll, Left/Right
  (or L/R) turn the page, B closes. Names switch between light blue and pink when the speaker
  changes; for a choice, the line you picked is highlighted.

**Nine save slots** (all editions)

- The load and save screens hold nine slots on three pages of three: L/R or Left/Right turn the
  page, and Up/Down past the first or last card continue on the next page. Saves of the original
  three slots load unchanged; a game without this patch sees only slots 1–3 and may overwrite the
  space of the others.

**Cheat menu** — all off by default.

Open Settings, from the base or from the map’s START menu, and press SELECT; L/R switch pages.

1. **Cheats**: max supply points, 99 of every part, allied SP never drops, unlimited allied ammo, unlimited actions, EXP and
   income multipliers (×1/×2/×3/×5), captures always succeed, GP02 nuke usable (the original never lets anyone fire it).
2. **Secrets**: every EV and profile in the gallery, the story flags (SP mode, routes cleared), Enter
   Third Route (turn it on before clearing stage 05 and 06SP follows, in a normal game too) and the
   Search count.
3. **Secret Characters**: 30 hidden pilots and awakenings. What you have already earned is locked;
   what you lack can be switched on, and it joins when a later stage ends.

Cheat settings are kept in your save.

## How to patch

- **In the browser**: open the [patcher](https://sdgds.dreamquest.club/en/tools/patch/), drop in
  your ROM, pick an edition and save the result. The ROM never leaves your computer.
- **With a patch file**: download the edition you want from
  [Releases](https://github.com/dyzz/sd-gundam-g-generation-ds/releases) and apply its `.xdelta` with
  [Rom Patcher JS](https://www.marcrobledo.com/RomPatcher.js/), Delta Patcher or
  `xdelta3 -d -s <Japanese ROM> <patch> <output>`. Each patch applies on its own to the clean
  Japanese ROM; `checksums.txt` has the hash of every patched ROM.

Play it in melonDS or DeSmuME, or on a flashcart.

**Known issues.** nds-bootstrap 2.3.0 and later (TWiLight Menu++ 27.12.3 and later) could crash the
earlier Chinese release while reading briefing text; this release moves that text out of the way.
If it still crashes for you, please open an issue with your loader version.

## Help improve the translation

The [story pages](https://sdgds.dreamquest.club/en/story/) show every stage’s script with the
Japanese beside the Chinese and English. Report awkward wording, wrong names and bugs in
[Issues](https://github.com/dyzz/sd-gundam-g-generation-ds/issues).

## Building from source

The repository holds the translation data, the tools and the documentation; no ROM. With Python
3.12 and `ndspy`:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python build/build.py <Japanese ROM> sd-gundam-g-generation-zh.nds   # Simplified Chinese
.venv/bin/python test/run_static.py sd-gundam-g-generation-zh.nds --jp <Japanese ROM>
```

The build checks the input ROM and every intermediate hash in `data/manifest.json`, and fails on a
mismatch. The English edition is built on top of the Chinese ROM (`build/en/build_rom.py`, see
[docs/EN.md](docs/EN.md)); the Traditional editions from their own corpora
([docs/ZH_HANT.md](docs/ZH_HANT.md)).

`build/build_editions.py --jp <Japanese ROM>` takes the text master and builds and checks all four,
side by side where they can run that way (about a minute on 16 cores), and expects the fonts in
`../fonts`. With [mds-runner](test/README.md) built it then plays every new ROM through the live tests
(several minutes; a ROM that passed is not played again; `--no-live` skips them). Four jobs run at a time; `--jobs N` changes that.
`build/make_release.py v2.x --jp <Japanese ROM> --out DIR` packs the four patches and `checksums.txt`
after checking that everything is committed, tested and documented.

All four editions preserve the Japanese ASGJ header CRC16 (`0x77DC`). After packing,
the builder adjusts reserved header bytes `0xB0–0xB1` and verifies the checksum.
This preserves a lookup key used by some flashcart menus. R4 save compatibility
still needs hardware testing.

Simplified Chinese SHA-1 for this revision:
* Standard image `fefd8442538b58362fa15ed87397874269e6f76d`
* 32 MiB padded image (`--pad32m`) `94747d5398aba892090f72ab166885ab9d9849c1`

| Document | Contents |
| --- | --- |
| [docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md) | The build step by step, and how to change one line |
| [docs/ROM_STRUCTURE.md](docs/ROM_STRUCTURE.md) | NDS container, ARM9 layout, autoloads, address tables |
| [docs/TEXT_SYSTEM.md](docs/TEXT_SYSTEM.md) | Text encoding, font atlases, renderers, dictionary |
| [docs/STAGE_FORMAT.md](docs/STAGE_FORMAT.md) | Stage files: dialogue blocks, pointers, growth |
| [docs/TRANSLATION_GUIDE.md](docs/TRANSLATION_GUIDE.md) | Translation rules, glossary, QA |
| [docs/TESTING_APPROACH.md](docs/TESTING_APPROACH.md) | Static gates, emulator tests, screenshots |
| [docs/HISTORY.md](docs/HISTORY.md) | The Chinese releases up to v1.6 (in Chinese) |

Most documentation is in Chinese.

## Credits

- The Simplified Chinese translation began as
  [cnut1648/sd-gundam-g-generation-ds](https://github.com/cnut1648/sd-gundam-g-generation-ds),
  which this repository continues.
- English, Traditional Chinese (Taiwan and Hong Kong), the redrawn graphics, cheat menu and bug
  fixes: [dyzz](https://github.com/dyzz).
- Fonts, all under the SIL Open Font License 1.1 (texts in `data/font/`): Fusion Pixel and
  GameHanFont (Chinese), MuzaiPixel (names and English), Chakra Petch (English banners), Noto Sans
  CJK SC (italic titles).
- Sister projects: [Marchwind 64](https://srw64.dreamquest.club/en/) (Super Robot Wars 64) and
  [srwz.dreamquest.club](https://srwz.dreamquest.club/).

This is an unofficial fan translation, not affiliated with Bandai Namco, Sunrise or Sotsu.
SD Gundam G Generation DS © Sotsu · Sunrise. Do not sell the patches or pre-patched ROMs.
