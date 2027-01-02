# ROM_STRUCTURE — the NDS container and the arm9 memory map

This document describes the physical layout of *SD Gundam G Generation DS* (Bandai 2005,
gamecode `ASGJ`, 32 MB cart) and the memory map the translated build relies on. Everything
here was verified against the shipped translated ROM and the Japanese original. File offsets
into the arm9 image convert to RAM addresses as `RAM = 0x02000000 + file_offset` (arm9 has no
overlays and is not compressed).

---

## 1. NDS container essentials

* **Header (0x0..0x200).** Standard NDS header. Fields that matter to a rebuild:
  * `0x2C` arm9 size — auto-set by `ndspy` on save to `len(rom.arm9)`.
  * **`0x60..0x64` = `57 66 41 00`** — the gamecard ROM-control (ROMCTRL) parameter. This is
    the **audio-critical header field**: builds that clobbered it shipped with broken/garbled
    audio (the SDAT streaming reads depend on the bus timing it encodes). Every build must
    assert these four bytes verbatim.
  * `0x6C` secure-area CRC — stale by design. The dump stores the secure area (ROM
    0x4000–0x8000) **decrypted** and flagged "already decrypted" (first 8 bytes
    `E7 FF DE FF E7 FF DE FF`), so the stored encrypted-form CRC never matches and the loader
    ignores it. Editing ModuleParams (which lives inside the secure area, see §3) is safe and
    needs no CRC recompute. `ndspy` does not recompute it.
  * `0x15E` header CRC16 — recomputed by `ndspy` automatically.
* **FAT / FNT.** The translated ROMs add one file after the cartridge's, `guide.bin` (id 3254, the in-game
  guide); every other id is unchanged. The cartridge has 3,254 files, all flat in `data/`, named in hex (`0.bin`…`fff.bin`) plus 101
  `_STG*.bin` stage scripts and one `sound_data.sdat`. **No standard Nitro formats**
  (no NARC/NCLR/NFTR/BMG) — everything except the SDAT is a custom Bandai container.
  Replacing files **by FAT index** and calling `ndspy` `rom.save()` round-trips the container
  byte-identically (proven: JP ROM + replaced arm9 + replaced files reproduces the shipped
  ROM bit-for-bit).
* **arm9** — 1,797,560 B in the original, 2,124,004 B translated (appended autoload payloads,
  see §3). Loads at `0x02000000`. **No overlays** (`y9`/overlay table empty of code that
  matters — the game never uses overlays).
* **arm9 footer ("nitrocode")** — 12 bytes stored after the image:
  `21 06 c0 de | 0c 0b 00 00 | 00 00 00 00`. Word1 = `0xB0C` = the arm9-relative address of
  ModuleParams, which never moves, so the footer is preserved verbatim. `ndspy` exposes it as
  `rom.arm9PostData` (`rom.arm9` itself EXCLUDES the footer).
* **arm7, banner, overlays, header params, every other file** — byte-identical to the
  Japanese original in the shipped translation.

### Text-bearing NitroFS files (the complete changed set)

101 `_STG*.bin` stage scripts (grown; see `STAGE_FORMAT.md`) plus 28 misc files and
six coupled gallery resources:

| file | JP size | role |
|---|---|---|
| `0.bin` | 219,828 | battle-voice barks, container 1 of 5 (in-place edits) |
| `1.bin` | 4,724 | battle-voice barks |
| `1dd.bin` | 804 | battle-voice barks |
| `1de.bin` | 33,984 | battle-voice barks |
| `c4f.bin` | 1,448 | battle-voice barks |
| `1da.bin` | 4,044 | ID-**ability** effect cards (packed; two offset-table copies in arm9, overflow records in pool A) |
| `1db.bin` | 9,220 | ID-**command** effect labels (in-place; offset table in arm9) |
| `1dc.bin` | 23,944 → **27,852** | combat **cut-in famous lines** (名台詞; grown +3,908 B; each record keeps its JP `00 05 <face>` header, arm9 offset table rewritten) |
| `1df.bin` | 3,344 | special-**ability** name records (RAM-resident from boot @ `0x0235992C`) |
| `1e0.bin` | 1,088 | special-**defense** descriptions (RAM base `0x023594EC`) |
| `31e.bin` | 2,432 | weapon names of the battle-voice `00 04` insert (u16 index + names; read whole into BtlLine_Next's 0x1000-byte stack buffer — the battle nameplates read arm9 pools) |
| `324.bin` | 58,272 | character/unit encyclopedia (図鑑) biography text |
| `c4b.bin` | 42,252 | encyclopedia (図鑑) text sibling of `324.bin` (dict-compressed JP → all-atlas ZH re-encode) |
| `388.bin` | 832 | captain-badge BG tiles (format id 0x000A, 4bpp raw tiles — graphics, not text) |
| `42d.bin` | 20,332 | Title and bonus-menu OBJ tiles (按START键！/开始/继续/附加; 普通模式/特殊模式/返回; 资料/角色/机体; EV回顾; 声音/BGM/SE) — original `START`/`EV`/`SE` rasters retained; Chinese labels use outlined, softened paint |
| `3d3.bin`–`3d7.bin` | 3,068 / 2,088 / 1,588 / 1,244 / 1,556 | BackStage root + all submenus (作战/编成/MS开发/系统; 作战内容/地图/索敌/进击; 配属/列表/别动队; 格纳库/系统图; 保存/读取/设置) — BG tiles regenerated and fixed-capacity repacked from committed 12x12 atlas cells; `MS` gets one pixel of added tracking |
| BackStage page chrome (28 files, `3bd`…`48f`) | small | breadcrumbs (编成›配属/列表/别动队, 作战›索敌/进击/索敌地图选择, MS开发›格纳库/开发系统图/系统选择), tabs 角色/机体/部件, buttons 决定/搭载/解除/移动/补给…分解/是/否, sort menu 更改排序, badges 已配属/出击中/战斗/地图 — `atlas_graphics` tables, fixed-capacity repacked |
| `3e3.bin` / `3e4.bin` | 9,744 / 5,616 | settings descriptions and normal/focused values (including the New Game+ animation row); both BG canvases are regenerated and repacked within their original tile capacities; the Chinese editions add the rows 对话姓名 and 游戏速度 (`chinese_layout`, TEXT_SYSTEM §3), English the second |
| `c34.bin` | 7,120 | save/load screen header, three `章节/回合/游戏时间` rows, and status badges (`开始前/普通/SP/通关`); 185 shared tiles and layouts 2–21 are rebuilt atomically inside the original custom-LZSS container |
| `478.bin` | 3,312 | in-combat force-HUD faction table (战舰/自军/友军/敌军) — raw 4bpp BG tiles (file id 949; tile block @ 0x610) |
| `48a.bin` | 3,312 | terrain/movement badge OBJ tiles (回避/万/泛/宇/空/地/水) — raw tiles, `offset = tile*32 + 784` |
| icon sheets `37c` `385` `380` `421` `496` `474` `49f` | small | 8px outlined weapon-row / ID icons (实/B 弹种, 命/弹/射/全/近/单, 间/回/待, 攻/防/他) and the 16px 间/待/避/万 badges; `380` also holds the PILOT/MF/舰长/战斗/地图 badges — `graphics` tables from `build/generate_icon_glyphs.py`, tiles rewritten in place (screen maps unchanged) |
| `216.bin` / `210.bin` | — | packed BG resources like the next row: squad sub-menu labels (`216`, chars in place) and the pre-battle 战斗开始 button (`210`, 1,352 → 1,948 B: redrawn chars appended as a new block, table[0] re-pointed) |
| `488.bin` | — | packed BG resource (battle-prep bottom screen): status markers B涂层/光之翼/DG细胞/雷尔姆·D/ABC披风 (parts 10-24, same art as `476.bin`) and 射单/近单/间 badges, chars recompressed in place |
| `4d7.bin` / `211.bin` / `212.bin` / `316.bin` | — | packed BG resources, same form and tool as the next rows: ID select 返回·取消, long-range attack confirmation 攻击开始 + 实 icon, long-range result 间 mark, team-attack quote tab 射击 |
| `320.bin` | 4,708 | packed BG resource: 17 special-defense names, 13 x 2 cells each (parts 2-18), loaded at BG tile `0x2F2` (270 tiles); tile set rebuilt by `utils/spdef_labels.py` |
| `4af.bin` | 13,760 | raw 4bpp tiles: plate start / end, digits and the 26 effect labels of the ID-command cut-in (`IDCmdCutin_BuildEffectLine` `0x020263F4`); geometry in `utils/cutin_labels.py` |
| `486.bin` / `215.bin` | 8,020 / 6,120 | packed BG resources (table → [0] LZSS chars, [1] palette, [2..] BG map parts): launch/split-move select 出击·移动 buttons; pre-battle weapon/ID select 待机·决定 buttons and the 实/单/间 icons — `graphics` tables from `build/generate_pack_labels.py` (`data/zh/pack_menu_labels.json`), chars recompressed into their original block, parts unchanged |
| `437` `444` `439` `43a` `442` `c35` `c2f` | small | bold italic gradient titles: extras pages BGM模式 / SE模式 / EV回顾 / 人物资料 (50音 tabs kept) / 机体资料, session-clear 关卡通关 + 通关EXP / 奖励EXP / 补给点 / 通关时间 / 捕获机体数 / 获得道具, level-up 升级！ — `graphics` tables from `build/generate_italic_titles.py` (`data/zh/italic_titles.json`), repacked inside each resource's tile budget |
| `42f` `3bc` `43c` `443` | small | map overview hint ×键：全图 and colony terrain badge 殖民地 (`atlas_graphics`); the 登場作品 caption's 場→场 on the character/unit profile pages (`graphics`, `build/generate_icon_glyphs.py`) |
| `b6e.bin` | 416 | parts **names** (40 entries: 30 real + 10 予備 spares; arm9 offset table, see map; the ZH build keeps the JP file and aims the table at pool A) |
| `b6f.bin` | 1,936 | parts **captions/descriptions** (own arm9 offset table) |
| `43f.bin` / `440.bin` | 428 → **633** / 440 | EV-viewer title string bank + 54-record offset catalogue |
| `322.bin` / `323.bin` | 5,500 / 2,192 → **3,184** | character gallery metadata (274 records) + shared name/series string bank |
| `b38.bin` / `b39.bin` | 4,800 / 2,160 → **2,838** | unit gallery metadata (239 records) + shared name/series string bank |

Everything not listed above (3,068 of 3,254 NitroFS files incl. `sound_data.sdat`) is byte-identical to JP.

---

## 2. arm9 RAM map (translated build)

```
0x02000000  arm9 static image (code + data pools), file offset == RAM - 0x02000000
   ...      translated string pools, caves, patched literals live in here ("resident")
0x021B6860  AutoloadStart == StaticBssStart: autoload source block begins here in the file;
            at runtime this region becomes BSS
0x021B6DB8  end of the ORIGINAL JP image (JP autoload list sat at file 0x1B6DA0..0x1B6DB8)
─ appended payloads (translated build only; contiguous in file AND in RAM) ─
0x023027A0  glyph atlas       (autoload #3)  0x25F80 B = 4,320 slots × 36 B   file 0x1B6DA0
0x02328720  relocated pool A  (autoload #4)  `size` B (≤ 0x40E0, now 0x6C4)  file 0x1DCD20
            the same copy carries, above the UI string bank: the speaker-plate name table at 0x0232B000
            (L.PLATE_MAP_RAM, ≤ 0x600 B), below it the save screens' page code at 0x0232AD40 (L.SAVE_UI_RAM,
            ≤ 0x2C0 B, data/patches/save_slots.json) and the capture reasons at 0x0232A980 (L.CAPTURE_CODE_RAM, ≤ 0x3C0 B,
            data/patches/capture.json); the START skip and small repairs fill a hole of the string bank at 0x0232A1E4
            (L.BATTLE_CODE_RAM, ≤ 0x400 B, data/patches/battle.json); and the dialogue log's code at 0x0232B600 (L.LOG_CODE_RAM, ≤ 0x800 B,
            data/patches/chat_log.json), more repairs at 0x0232BE00 (L.REPAIR_CODE_RAM, ≤ 0x200 B, data/patches/repair.json), then the in-game guide's resident code at 0x0232C000 (L.GUIDE_CODE_RAM,
            ≤ 0x400 B, data/patches/guide.json); the copy ends there
[0x0232C400, 0x0232C800)  dialogue log state (L.LOG_STATE_RAM): in pool A's durable span but outside every
                          autoload copy, so a soft reset keeps it (its key resets it on a new stage file)
0x02121000  resident pool B (retired JP atlas) 0x0A3D8 B                       file 0x121000
            new 4-entry autoload list right after pool A (file 0x1DCD20 + size,
            0x30 B; 0x1DD3E4 with the 0x6C4-B bank); the arm9 image ends 0x30 B later (0x1DD414)
─ fixed runtime regions (same in JP and translated) ─
[0x021B6860, 0x023027A0)  crt0 BSS-clear range (StaticBssStart..StaticBssEnd)
 0x0232C800               stage (_STG) load buffer base, size 0x13800 → ends 0x02340000
[0x0232C800, ~0x0233F4xx) runtime work-buffer + its growth/overflow zone (stage-dependent!)
[0x02340000, 0x023489AC)  upper work buffer
[0x02340000, ~0x023546xx) battle-scene buffers (fixed addresses in code, §2.1)
[0x02358000, ~0x023786xx) BackStage work area (fixed addresses in code, §2.1)
[0x0239F590, ~0x023C0000) battle effects / cut-ins, title & opening BGs (fixed addresses, §2.1)
 0x02348A00               SDK arena-lo in the translated build (JP: 0x023027A0) — bookkeeping only
 0x023C0000               SDK arena-hi (unchanged) — bookkeeping only; nothing allocates (§2.1)
[0x023C0000, 0x023D8D14)  ARM7 resident code + data (99.3 KB), copied by ARM7 at boot (§2.1)
[0x023D8D14, 0x023E0000)  rest of the ARM7 reserve (28.7 KB); no writes seen
[0x023E0000, 0x023EC000)  unused by the game (48 KB); other nds-bootstrap modes may use it
[0x02121000, 0x0212B3D8)  resident pool B — inside retired atlas, before BSS
[0x0211A3A0, 0x0211B0A0)  renderB extension tier (routine + 103 cells, slots 2093..2195) — retired atlas hole A
[0x0211B0A0, 0x0211C1FC)  ID-command detail overflow pool (idcmd_detail_overflow.json) — retired atlas hole A
[0x0211CD80, 0x0211D5D4)  system text bank (win/lose conditions, terrain) — retired atlas
[0x0211D600, 0x0211FE88)  ID-command name bank (8x12 renderB names) — retired atlas (capped at 0x02120500)
[0x02120500, 0x02120F10)  trampoline Latin advance table + left-bearing cells — retired atlas
[0x02120F10, 0x02121000)  re-homed trampoline UI labels (retired_atlas_labels.json) — retired atlas
[0x0212B3D8, 0x0212C3D8)  re-homed UI labels (atlas_tail_labels.json) — retired atlas tail after pool B
[0x0212C3D8, 0x0212D770)  金手指 cheat-page and event fast-forward code cave (data/patches/qol/cheat.c, fastforward.c, QOL_CAVE) — retired atlas tail
[0x023EC000, 0x023FC000)  nds-bootstrap first ROM-in-RAM preload window (forbidden)
[0x023FC000, 0x02400000)  nds-bootstrap card engine + system shared area (16 KB; header at mirror 0x027FC000)
 0x027C0000               DTCM (renderer contexts/scratch live here — invisible to main-RAM dumps)
 0x01FF8000               ITCM
0xFFFF0104 / 0xFFFF0108   BIOS unhandled data-abort spin (every hard "black screen" freeze
                          parks the PC here — the universal crash signature)
```

Key derived facts:

* **File↔RAM delta for the appended block:** file `[0x1B6DA0, 0x1B6DA0 + 0x25F80 + size)` (now
  `0x1DD3E4`) maps to RAM `[0x023027A0, 0x02328720 + size)` with a single delta **`+0x0214BA00`** (atlas + pool A are
  contiguous in both spaces). Pool B is resident (RAM = file + `0x02000000`).
* **Why the atlas sits at exactly `0x023027A0`:** that address is `StaticBssEnd` — the
  *exclusive* upper bound of the crt0 BSS clear — and was the original arena-lo. Anything
  appended *below* it is zero-filled at boot; anything at/above it and below the (bumped)
  arena-lo is safe from both the BSS clear and the heap. Early in the project a font appended
  right after the image (~`0x021B6DC4`) was silently zeroed by the BSS clear and then
  heap-allocated over — the relocation only works at the BSS boundary with arena-lo bumped.
* **Pool A (`0x02328720`) is only partially durable.** Its RAM range overlaps the stage
  buffer and work-buffer zone: only `[0x02328720, 0x0232C800)` (16,608 B) survives all
  gameplay. The rest of that band gets overwritten by the stage loader / growing combat heap
  — the source of a whole class of "renders garbage only deep into the game" bugs (see
  `LESSONS_LEARNED.md`, memory section). Strings that must survive every stage live either in
  the resident image (< `0x021B6DB8`) including pool B (`0x02121000`, retired original atlas).
* The **work-buffer growth is roster/progress-dependent**: nominal top `0x02337040`,
  observed overflow to `0x02337CC4` on early saves and past `0x0233F400` by mid-game saves.
  No fixed "safe dead band" exists inside `[0x0232C800, 0x02340000)`.

### 2.1 Decomp-verified memory facts (2026-12-03)

Checked against the full ARM9 decompilation (every game function decompiled; `relocs.txt`,
symbol map) and a raw literal scan of the JP `arm9.bin` and of the TWiLight build
(`sdgundam-v1.6-ev-team-twilight-local-20261003.nds`, sha1 `7e3563e7`), plus the ARM7
autoload table and melonDS runner read-backs of the JP ROM and that build (frames 5 / 120 /
900). No new hardware run.

* **There is no game heap.** The binary contains only `OS_SetArenaLo` / `OS_SetArenaHi`
  (called from `OS_Init` / `OS_InitArena`); no arena getter or allocator was linked in. The
  arena bounds are bookkeeping, so bumping arena-lo to `0x02348A00` changes nothing at run
  time. Sound heaps are static BSS arrays (`Sound_Init` `0x0209E794`).
* **The game uses fixed buffers written straight into its code.** Lowest is the stage file
  at `0x0232C800` (`Stage_LoadScriptFile`). Then battle-scene buffers `0x02340000`–`0x023546xx`
  (`BtlScene_*`, `BtlFx_*`, `MenuSoubi_*`), BackStage `0x02358000`–`0x023786xx` (`Bstg*`), and
  battle effects / cut-ins / title and opening BGs `0x0239F590`–`0x023BFFA8`. The table lists
  start addresses; it is backed by the existing runtime finding that `[0x02328720, 0x0232C800)`
  survives all gameplay.
* **`[0x023027A0, 0x0232C800)` (0x2A060 B) is the only main-RAM gap the original game never
  uses**: atlas `0x25F80` B + pool A `0x40E0` B. Since the 2026-12-07 compaction pool A
  holds the 12 strings `ui.json` / `units.json` point at plus, since phase 4, the 120
  full ID-command summaries (132 strings, 0x6C4 B, packed from offset 0); the rest of the `0x40E0` B is free for new strings (`capacity` field; the build
  refuses a larger `size`). It sits above `0x02190000`, so never a unit/pilot name there.
  The old 0x2028C-B bank (128 KB of dead relocation data copied onto the fixed buffers at
  every boot) is gone.
* **Retired JP atlas = `g_Font1Glyphs` `[0x0211A2A0, 0x0212D770)`**, 2,196 glyphs × 0x24.
  Its only reader is `Text_DrawGlyphFont1` (`0x02013108`) through the literal at `0x0201315C`,
  which the build retargets to `0x023027A0`; nothing writes it. The other relocations into
  the range are false positives (bytes inside `g_Mecha`, `g_MechaIcons`, `g_EfxDefs`, and Thumb
  instruction halfwords). The block at `0x0212D770` is the font-1 macro table
  (`g_TextMacroTables[1]`); its streams are table-relative and lie above pool B.
* **Font-1 code space is 4,320 glyphs.** `Text_ParseString` / `Text_PushCode`: bytes
  `0x00–0xDF` are codes; `0xE0xx–0xEFxx` map to `code − 0xDF20` (up to `0x10DF`); `0xF000+` are
  macros. The 4,320-slot ZH atlas covers every reachable index, and going past it needs a
  codec change (e.g. reclaiming the macro range after proving no ZH text uses it).
* **Pool B consumers are complete.** The four code literals retargeted into pool B replace
  every use of `g_StrFreeBattle` (`Stage_GetInfoStr14`, `SubMode6_Init`, `SaveMenu_DrawSlotCards`)
  and `g_StrCannotSelect` (`0x0204358C` plus two `g_BstgHandlerCaptions` entries at `0x021B5064`
  / `0x021B509C`).
* **The only SDK function the build changes is the arena-lo literal** (`0x020A48F8`). No card or
  file-system code that nds-bootstrap locates by signature is touched; the changed
  `0x020B7xxx` "functions" are mislabelled data.
* **`[0x023C0000, 0x023D8D14)` is ARM7's resident code and data.** ARM7 module params at
  `0x02380158` point to its autoload list `[0x023A7200, 0x023A7218)`: entry 1 copies 63.1 KB
  (+ 13.7 KB BSS) to ARM7 WRAM `0x037F8000`; entry 2 copies file `0xFDE8`, `0x17418` B (93.0 KB)
  + `0x18FC` B BSS (6.2 KB) to `0x027C0000`, the mirror of `0x023C0000`. The copy lands in boot
  frames 2–5, and the runner reads back bytes identical to `arm7.bin` in both the JP and the
  translated build. ARM9 arena-hi `0x023C0000` is the boundary that reserves this for ARM7.
* **Why `0x023D7000` failed.** That candidate put pool B at `[0x023D7000, 0x023E13D8)`, which
  overlaps the ARM7 resident block by `0x1D14` B (7.3 KB). In py-desmume ARM7 copied after the
  ARM9 autoload and overwrote the text from `0x023D7418` (bank offset `0x418`, 5,068 bytes
  differ; white screen). If the order were reversed the ARM7 program itself would be damaged,
  so a hardware run that "works" does not make that placement safe.

#### Main RAM by owner, with sizes

| Range | Size | Owner |
|---|---:|---|
| `0x02000000–0x0211A2A0` | 1,128.7 KB | ARM9 program |
| `0x0211A2A0–0x0212D770` | 77.2 KB | retired JP atlas: ZH pool B 41.0 KB, EV/TEAM bank 1.7 KB, system text bank 2.1 KB, ID-command name bank 10.1 KB, trampoline Latin 2.5 KB, renderB extension tier 3.3 KB, ID-detail overflow pool 4.3 KB, tail labels 8.9 KB, caves; the 196 B at `0x0211C53C` and the unused tails of each pool are the only spare bytes (`python -m utils.capacity`) |
| `0x0212D770–0x021B6860` | 548.2 KB | ARM9 program (rest) |
| `0x021B6860–0x023027A0` | 1,327.8 KB | ARM9 BSS (cleared at boot) |
| `0x023027A0–0x02328720` | 151.9 KB | ZH glyph atlas |
| `0x02328720–0x0232C800` | 16.2 KB | ZH pool A: UI string bank (up to `0x0232A980`; battle code in its hole `0x0232A1E4..0x0232A5E4`), capture-reason code `0x0232A980..0x0232AD40`, save-screen page code `0x0232AD40..0x0232B000`, speaker-plate table `0x0232B000`, dialogue log code `0x0232B600..0x0232BE00`, more repairs `0x0232BE00..0x0232C000`, guide code and the GP02 nuke cheat (`nuke.c`, called from `0x106DC` and `0x69222`; its fire scene `nuke_fx.c` is loaded from `guide.bin` to `0x023BF000`) `0x0232C000..0x0232C400`, log state `0x0232C400..0x0232C800` |
| `0x0232C800–0x023C0000` | 590.0 KB | game fixed buffers |
| `0x023C0000–0x023D8D14` | 99.3 KB | ARM7 resident code + data |
| `0x023D8D14–0x023E0000` | 28.7 KB | ARM7 reserve, no writes seen |
| `0x023E0000–0x023EC000` | 48 KB | unused by the game |
| `0x023EC000–0x023FC000` | 64 KB | nds-bootstrap ROM-in-RAM preload (v2.16.0 dump) |
| `0x023FC000–0x02400000` | 16 KB | nds-bootstrap card engine + system shared area |

#### Verdict for the TWiLight placement

Safe at the memory level. Every byte the translation adds lies either in the retired JP atlas
(read only through the retargeted literal, never written) or below `0x0232C800`; nothing lies
in the ARM7 block or in any range nds-bootstrap used in the dump. The old high pool B
overlapped the preload window by 20.5 KB (the Data Abort); the `0x023D7000` candidate overlapped
ARM7 by 7.3 KB. Runner read-backs to frame 900 show pool B, the atlas and the pool A head intact
and the ARM7 block unchanged. Still open: hardware runs (TWiLight / DSi / 3DS, other
nds-bootstrap modes), and the pre-existing pool A tail overlap, which is unrelated to TWiLight.

---

## 3. ModuleParams and the autoload mechanism

The crt0 (`0x02000888`) calls the autoload copier at **file `0x9C4` / RAM `0x020009C4`**
*before* the BSS clear. Disassembled behaviour (the #1 rebuild risk — get this exactly right):

```
r0 = ModuleParams (@0x02000B0C)
r1 = AutoloadListStart (MP+0x00)     r2 = AutoloadListEnd (MP+0x04)
r3 = AutoloadStart     (MP+0x08)     ; ONE continuous SOURCE cursor
for each 12-byte list entry {ramAddr, size, bssSize}:
    copy `size` bytes word-wise from r3 to ramAddr   ; r3 NEVER resets between entries
    zero-fill `bssSize` bytes after the destination  ; consumes NO source
```

* The list is walked **forward**; the source is the per-entry payloads **concatenated in list
  order**. Any main-RAM destination works (no filtering).
* **ModuleParams @ file `0xB0C`**: `+0x00` AutoloadListStart, `+0x04` AutoloadListEnd,
  `+0x08` AutoloadStart (`0x021B6860`, unchanged), `+0x0C` StaticBssStart (`0x021B6860`),
  `+0x10` StaticBssEnd (`0x023027A0`). Only the first two words are patched.
* **JP list** (file `0x1B6DA0`): 2 entries — ITCM `{0x01FF8000, 0x520, 0}`,
  DTCM `{0x027C0000, 0x020, 0}`.
* **Local translated list** (file `0x1DCD20 + size`, now `0x1DD3E4`): 4 entries — ITCM, DTCM, then
  `{0x023027A0, 0x25F80, 0}` (glyph atlas), `{0x02328720, size, 0}` (pool A, `size` ≤ `0x40E0`). Adjacency must be exact: the payloads are inserted at
  file `0x1B6DA0` (displacing the old list), and
  `0x520 + 0x20 + ΣpayloadSizes == newListFileOff − 0x1B6860` or the source cursor lands in
  the wrong place. Payload sizes must be multiples of 4 (the copy loop is word-wise).
* ModuleParams sits inside the secure area — safe to edit in place (§1).

---

## 4. ADDRESS MAP (consolidated)

All addresses verified against the final shipped ROM. "file" = arm9 image offset;
RAM = `0x02000000 + file` unless stated. JP→ZH columns show patched literals.

### 4.1 Boot / layout / heap

| what | file | RAM / value |
|---|---|---|
| autoload copier routine | `0x9C4` | `0x020009C4` (called from crt0 `0x02000888`) |
| ModuleParams | `0xB0C` | ListStart JP `0x021B6DA0` → ZH `0x021FCFAC`; ListEnd JP `0x021B6DB8` → ZH `0x021FCFDC`; AutoloadStart/BssStart `0x021B6860`; BssEnd `0x023027A0` (all others unchanged) |
| BSS clear range | — | `[0x021B6860, 0x023027A0)` — nothing translated may live here |
| arena-lo literal | `0xA48F8` | JP `0x023027A0` → ZH **`0x02348A00`** (pinned `HEAP_FLOOR`, the value every release shipped; nothing allocates from the arena, §2.1) |
| arena-hi literal | `0xA496C` | `0x023C0000` (unchanged; do not touch) |
| glyph-atlas autoload payload | `0x1B6DA0` | → RAM `0x023027A0`, `0x25F80` B (4,320 × 36) |
| pool A autoload payload | `0x1DCD20` | → RAM `0x02328720`, `size` B (now `0x6C4`) |
| pool B resident payload | `0x121000` | → RAM `0x02121000`, `0xA3D8` B; mission briefings, 18 BackStage help strings, and chapter titles |
| new autoload list | `0x1DCD20 + size` | 4 × 12 B; the arm9 image ends right after it |

### 4.2 Text decode / render engine

| what | file | RAM / notes |
|---|---|---|
| string decoder loop | `0x132E0` | `0x020132E0` — per byte until `00 00` |
| per-char dispatcher | `0x1327C` | `0x0201327C` — `≥0xF000` recurse dict; `0xE000..0xEFFF` slot = code−0xDF20; builds slot array at ctx+0x1A |
| drawer | `0x13220` | `0x02013220` — ctx+0x64 bit0=1 → renderA, 0 → renderB |
| renderA 12×12 rasterizer | `0x13108` | `0x02013108` — reads `atlas + slot*36`; **NO bounds check** (OOB slot ⇒ sparkle) |
| renderB 8×16 rasterizer | `0x13160` | `0x02013160` — calls the dispatch trampoline |
| render-dispatch trampoline ("the cave") | `0x11A2A0` | `0x0211A2A0` — `if slot ≥ 0x894 (2196): renderA(slot) else renderB_font + slot*32`. Routes every high slot to the 12×12 atlas on renderB-path screens |
| **renderer atlas pointer** | **`0x1315C`** | JP `0x0211A2A0` → ZH **`0x023027A0`** (THE relocation literal) |
| renderB font-base literal | `0x1321C` | `0x02133F14` — must stay the in-image font (a historic relocation to `0x02326E00` garbled all JP UI kanji) |
| decoder-bypass branch | `0x1322C` | must be `11 d1` (`bne`); NOP `c0 46` forces all UI text down the raw path ⇒ global garble |
| in-image JP atlas (dead after relocation) | `0x11A2A0..0x12D770` | 2,196 slots × 36 B; reusable cave space in the translated build |
| alt (name) dictionary | `0x12D770..0x133F14` | `0x0212D770` — canonical pilot/unit/name macro store (e.g. `F0BC`=アムロ); ジオン entry 12 @ `0x212F777`, 連邦 entry 30; ザンジバル entry 1832 @ file `0x13162D` |
| renderB 8×16 UI font | `0x133F14` | `0x02133F14`, 32 B/glyph |
| primary dictionary | `0x1444B4..0x14AC34` | `0x021444B4` — dialogue/data macro store. **Clobbering it freezes combat** — treat as read-only |
| dictionary selector | `0x16B868` | `[0x0216B868]=0x021444B4` (primary), `[+4]=0x0212D770` (alt) |
| renderB/direct label arena | `0x14AC34..0x14BD84` | stat/UI label strings; includes the source-asserted `万/泛/宇/空/地/水` abbreviations, two-leading-blank `章节` chrome, and `进入下一章节` help text; bounded immediately before the unit-icon bank |
| unit-icon graphics bank | `0x14BD84..0x15D6C4` | 250 × 24×24 4bpp thumbnails; immutable vs JP (`unit_icon_bank_frozen`) |
| map command-menu graphics | `0x16702C..0x167AFC` | `g_MenuGfx[0]` (pointer table `0x168468`; parts 2–75 at `0x167B80..0x168468`, MapCmdMenu_DrawList / _DrawSub): LZSS block, descriptor `0x80000ACC`, 167 tiles. `utils/map_command_menu.py` repaints 移动/攻击/间接/捕获/队列/出击/装备/情报/确定, 个别 and 通常攻击/小队攻击 in the existing tiles (no part or pointer changes) and recompresses into the 2,764-byte block (2,576 B used); ID/交信/全体 keep their art. Gate `map_command_menu_graphics` |
| battle START-menu graphics | `0x168598..0x168F52` | existing LZSS block: descriptor `0x800009B6` reserves 2,486 compressed bytes and expands to 5,824 B / 182 tiles. The Chinese rebuild (all 14 menu items incl. 全体地图/胜利条件/部队一览, the hand-drawn 览) uses 2,033 B and 131 tiles; the remaining bytes/tiles stay capacity slack, not appended data |
| battle START-menu layouts | `0x168FB8..0x169338` | layouts 2–22 are atomically rebuilt in the existing 804-byte arena (792 B used); pointer entries 2–22 at `0x1692E4..0x169338` are repointed inside that arena. Proven translated surfaces are `回合结束/保存/读取/设置`, `结束回合？`, and `是/否`; unobserved layout labels remain JP |
| OBJ-text path (engine A) | — | `0x0202BC74 → 0x02013C00 → 0x02013220 → 0x02013704` → OBJ VRAM `0x06400000` |
| dialogue nameplate setup | `0x2BA38..0x2C42E`, IF mirrors `0x652E4`/`0x65308` | Chinese editions (2026-12-17): name sprite 14×2 tiles `780..807` (create `0x2BED2` / `0x652E4`), body 27×4 `808..915` (`0x2BD2E`, `0x2BEF6`, `0x65308`), continue/choice cursor `916..919` (`0x2BA38`, `0x2BB00`), right-choice bracket `920..923`; cave calls at `0x2BDCC` (name), the seven frame copies into `nameplate.c`; name table at `0x0232B000` (pool A). Descriptor height (2), flags (0x80, mode0) and penY (`0x2BCE8`, +0) stay JP; `c31.bin` is JP. The English build restores the JP bytes. Gate: `dialogue_nameplate_geometry` |
| in-game guide (START menu 攻略) | `0x17102`, `0x17152` (items to wrap over: 4 → 5), `0x171E4` (first SELECT handler 4 → 5), `0x17300` (handler table literal), `0x1712A`, `0x17178`, `0x171CC`, `0x17244`, `0x17298`, `0x176C8` (MapSysMenu_Draw) | All editions (2026-12-20). The menu art has an unused fifth item (BG layouts 9 / 16, 全体マップ), now the label 攻略. `Guide_Open` (`data/patches/qol/guide.c`, pool A `0x0232C000`) loads `guide.bin`'s fixed part (head, page code, texts, glyphs) at `0x02346000` and runs the page code (`guide_page.c`) there. While the page is open: bitmap `0x02340000`, saved VRAM `0x02358000`, stage block `0x0235F000`, progress block `0x02361000`..`0x02365000`; battles, BackStage and the map windows load those areas anew when they open. Text, conditions and file format: `utils/guide.py`. Gate: `ingame_guide` |
| dialogue log (SELECT) | `0x2BB82`, `0x651B0` (Text_LoadFontPalObj, once per message), `0x2BB3C`, `0x6516A` (frameless blocks), `0x2BA0C`, `0x2BA80`, `0x2BAC2`, `0x2BBD2`, `0x651EE` (frame ends of the choice, auto page, key wait and both typing loops) | All editions (Chinese 2026-12-17, English 2026-12-21): calls into `data/patches/qol/chatlog.c` at `0x0232B600` (pool A); the state (128 entries: text address, speaker, answer, name colour) at `0x0232C400`. While open, VRAM is saved in the battle-scene buffer `0x02340000` (BackStage / menu events) or the BackStage work area `0x02358000` (map). The name is drawn as the edition's story plate draws it (the log reads MsgWin_DrawText's body tile base at `0x2BD2E`: `0x1C` Chinese 12 px plate, `0x14` the JP plate the English build restores). Gates: `chat_log`, English `en_chat_log` |
| double speed; files opened by number | `0x16DE8` (Sys_WaitVBlank's OS_WaitIrq), `0xA2580` (FS_OpenFile's FS_ConvertPathToFileID) | All editions (2027-01-02). Linked behind settings.c over the 設定 functions `0x509C8..0x51370`, for the cave has no room. `Fast_WaitVBlank` (`fastforward.c`): every second frame (R + A in an event: three of four) does the VBlank handler's work without waiting; it clears IRQ_CHECK bit 0 (`0x027C3FF8`) after a wait, which OS_WaitIrq leaves set, and the key edge words in an added frame, since Pad_Update runs in the VBlank. `File_Find` (`fileid.c`): the directory is in name order, so a "%x.bin" has a computable id; gate `file_id_lookup` holds the formula to the ROM's directory. |
| nine save slots (load / save screens) | core `0x85AD8..0x85D48` over Save_ReadSlotSummaryAll / ListFreeBlocks / GetLatestBlock / ScanBlocks; calls `0x84E82`, `0x858C0`, `0x85906`, `0x8599E`, `0x85A12`, `0x85A84`, `0x84222`, `0x84540`, `0x84550`, `0x8455C`, the six SaveMenu_DrawCards calls `0x84164`..`0x84616`, Sub_Update `0x8437A` / `0x84664`; jump at `0x838B8` (Save_AnySlotValid) | All editions (2026-12-21), `data/patches/qol/saveslots.c`. Logical slots 0,1,2,4..9 on three pages (3 stays the system record, so old saves load as they are); the free-block list puts a slot's own newest block last. Page code at `0x0232AD40` (pool A), slot wrappers in the guide block. Page label and number tabs 4–9 draw into BG characters `0x300..0x33F` (one set per card text bank). The JP C++ exception index (`0xB4198..0xB41BC`) still names the replaced functions: allowlisted in `_paved_ref_allowlist` |
| START or B skips a battle scene | `0x57C58`, `0x57E66`, `0x58324` (the three BtlScene_Run calls, not the title demo's), `0x63C92` (BtlDemo_CheckAbort in BtlS_WaitFrame), `0x63F4A`, `0x63F64`, `0x63F96` (the end of BtlScene_Run) | All editions (2026-12-26), `data/patches/qol/battle.c`. `Skip_Scene` sets the demo's jump buffer `0x0227CFE4`, every scene frame longjmps out while START is held, or B if it has been up in a scene of this attack; then tasks, sounds, message window and the sprites created since are cleared (those of before carry bit 7 of SpriteObj.colors256, set as the scene starts: the map's three cursors are made once for a stage and must stay; v2.3 lost them), the units are placed anew and BtlS_PlayResultAnim(3) counts the result, as BtlPre_Main does with the animation off. The results are computed before the scene. |
| capture reasons | `0x1DBD0`, `0x1DC90` (MapCmd_CanCapture), `0x1D77E` (menu item palette), `0x1DEA0` (MapCmd_Dispatch) | All editions (2026-12-26), `data/patches/qol/capture.c`. Listed in grey only for an enemy that meets every rule of Unit_CanBeCaptured but its flag 0x40, or after the 40 captures of a stage. |
| repairs of the original | `0x95FFA`, `0x2FFA4`, `0x1C574`, `0x19842` | All editions (2026-12-26), `battle.c`: pilot value 0xB (indirect hit +15%) added in type-2 battles (this one in `capture.c`, for room); an event battle's nameless weapon -> weapon 0; a pushed-out unit's reserved cell taken meanwhile -> the nearest free one; capture rate 10 drawn as 10. |
| repairs of the original, 2 | calls `0x5FA36`, `0x607E`, `0x57BC0`, `0x57E9C`, `0x2DFBE`, `0x2DE40`, `0x5156`, `0x5820E`, `0x5821E`; bytes `0x5C74`, `0x86274`, `0x86284`, `0x10D652`, `0x10D6B2`, `0x10D712` | All editions (2026-12-29), `data/patches/qol/repair.c` at `0x0232BE00` (L.REPAIR_CODE_RAM, <= 0x200 B, data/patches/repair.json): which side regenerates in an indirect attack; the AI weighs weapons for a normal battle; level-up window over all targets of an indirect attack, weapons given back when the confirm screen is cancelled (these two in capture.c); a joining pilot's upgraded machine; Zabine leaves after SP4A / SP4B / SP4S, a row that keeps a pilot counts over the script's state; the AI weighs an area repair by the units it can heal. Bytes: the AI's maximum HP (Unit_GetHP -> Unit_GetMecha), the phase of a seal / move lock in the suspend save, Rezin's (Lezun) own machine. |
| Norma's Imperator turns pink once upgraded twice | `0x11AC8` (literal of Mecha_GetPaletteFileId `0x02011780`) | All editions (2027-01-02). The last id with the grey palette file 0xA1C, 0x255 -> 0x254: only the machine upgraded twice (0x255) is pink. |
| engine-B generic text helper | `0x12EFC` | `0x02012EFC(ctx,Xpx,Ypx,str,[sp]=count)`; init veneer `0x02012F75 → 0x02013D64(ctx,mapbase)` |
| engine-B char-tile copy helper | `0x12C40` | `0x02012C40` — advances tile cursor by `r7=(penPx+7)>>3` @ `0x12C4A`; tilemap last-writer `strh` @ `0x02012CCC`. The r7-over-advance is the ghost/aliasing bug family |
| 配属 ID/ability char-tile banks | `0x56B70` / `0x5693C` | left ID titles start at tile `0x263`; 3 rows × 2 tile rows × max 12 tiles reserve `0x263..0x2AA`. JP placed the right ability bank at overlapping `0x29F`, so its later copies overwrote the third title's lower glyph halves. ZH patches the ability-base literal to `0x2AB`, reserving `0x2AB..0x2F2` below the next `0x300` bank (gate `assignment_id_tile_partition`; live oracle `test/live/test_assignment_id_render.py`) |
| engine-A copy helper / twin | `0x13590` / `0x136A8` | menu-text copy path; char base `0x06000000`, map `0x0601F000` (not the pre-battle current-label rows below) |
| glyph plot rasterizer | `0x12FE4` | `0x02012FE4` (trampoline point `0x12FE6`); DTCM tile contexts alias row1[col0] onto row0[stride8], so a 12px glyph crossing the declared row width can corrupt adjacent graphics. Row-wrap clip cave `0x11C448` (gate `glyph_row_clip`): maps `0x06009800`/`0x0620F000`/`0x0601E000` (weapon-select) whole-map + raster context `0x0620E800` whole-context via the tier-3 block at `0x11C398`. That shared battle-confirmation destination carries the current-weapon name (`0x0207EEFE → 0x02012F58`, ctx `0x027C3308`, stride8=12/96px, height=2, style=2; 强夺高达 slot-0 freeze, 2026-07-26) and current-ID name (`0x0207F170` accessor → `0x0207F184` renderer, stride8=8/64px; injected overlong-ID lower-strip corruption, no freeze). Both call-site widths and the shared clip block are pinned. The chain then admits map `0x0600F000` whole-map via the tier-2 block at `0x11C3E4` (编成 别働队 detachment top-screen nameplate; issue #18, 2026-07-22) + maps `0x0600E000`/`0x0600F800` under the exact 13×2 list-context signature (instrumented sweep 2026-07-19: sig-matches occur ONLY on the Profile lists / dev tree; all other draws on those maps carry different stride/style/origin). EV 鉴赏 shares `0x0600F800` but uses origin 0 / stride8 24 / height 2 / style 3; its dedicated guard at `0x11C51C` clips a 4-pixel chunk when its last pixel (penX+localX+3) reaches the stride, so the stock 24-slot padding cannot wrap into and erase the first glyph's lower strip (2026-07-23; end-of-chunk test 2026-12-06, after proportional Latin left titles of width ≢ 0 mod 4 spilling 1–3 px past the start-column test). |
| scratch buffer for text compose | — | `0x02022854` (0x800 B); memcpy `0x0200D834`, memset `0x0200D85C` |
| engine-B BG2 (info panels) | — | char base `0x06200000`, map base `0x0620F000`; BackStage list map base `0x06009800`; fixed ID-page cells `0x0620F1B0/B2` |
| panel compose scratches | — | 1db → `0x027C37D4`; 1da → `0x027C36F4`; defense compose `0x027C37F0`; per-panel scratch `0x0227D5A0` (dispatch `0x0209EBAC`) |

The local EV/TEAM extension reserves file `0x11C600..0x11CC9C` (RAM
`0x0211C600..0x0211CC9C`) in the retired atlas, after the rendering caves.
Its first 48 bytes contain four EV03 fragments; the remaining bytes contain
13 deduplicated native TEAM chains, reached by the original 15 table entries.
The builder rejects overlap with other head writers; the independent
`special_team_dialogue` gate checks the actual resident bytes and original
speaker/page/continuation topology. Allocations are recorded in the relocation
ledger. The separate local TWiLight fix embeds pool B at `0x02121000..0x0212B3D8`
and removes its former fifth autoload entry; the font/UI entries and heap
bounds remain unchanged.

The system text bank (2026-12-03) reserves file `0x11CD80..0x11D5D4` (RAM
`0x0211CD80..0x0211D5D4`, 2,132 B, ledger pool `retired_atlas_system_text`)
between the EV/TEAM bank and pool B. It holds the 113 win/lose condition texts
(`g_CondTexts` `0x0216A418`, two NUL-terminated lines each, font mode 1, at most
18 codes per line) and 62 of the 67 terrain names (`g_TerrainTable` `0x020E6D70`,
68 records, name pointer at +0 of each 0x10-byte record, font mode 0, 12 codes;
records 1, 11, 48, 55 and 65 stay with `data/zh/ui.json`; records 64, 66 and 67
were missed until 2026-12-06 because the extractor stopped at record 63). Until 2026-12-03 ui.json also
re-aimed records 21 and 38 (misfiled as ability names, showing 全得 and 基地 for
地面 and 衛星) and the battle name pool rewrote record 28's 廃墟 in place as 导弹;
those three now belong to this bank. Each re-aimed
table word is a pointer repoint with its JP value asserted
(`utils/system_text.py`). The NitroFS name lists `1ea.bin` (BGM), `b74.bin` (SE),
`44a.bin` (free-battle stages) and `b40.bin` (development-tree systems) are
rebuilt from `data/zh/files/system/` (owner ruling 2026-12-06: BGM titles keep their
JP bytes untranslated; SE names draw in the 8px renderB name face); the last two are indexed by ARM9 offset
tables `[count, offsets…, file size]` at `0x177E7C` (12 words) and `0x177EDC`
(17 words), whose offset and size words the builder rewrites.

The ID-command name bank (2026-12-04) reserves file `0x11D600..0x11FE88` (RAM
`0x0211D600..0x0211FE88`, 10,376 B, ledger pool `retired_atlas_idcmd_names`)
between the system text bank and pool B. It holds the deduplicated full ID-command
names compiled from `data/zh/characters.json` (`utils/idcmd_names.py`); each of the
1,410 `IDCmdTable` name words (`0x020EC994` + idn×0x24) is a pointer repoint with
its JP value asserted. The names draw from renderB slots whose cells
(`0x02133F14` + slot×32) the build overwrites with the 8×12 name glyphs of
`data/font/idname_glyphs.json`; the previous short names in pool A
(`ui_names_bank`) were dropped in the 2026-12-07 compaction.  The bank may grow up to
`0x02120500`.

The trampoline Latin block (2026-12-04) reserves file `0x120500..0x120F10` (RAM
`0x02120500..0x02120F10`, 2,576 B, ledger pool `retired_atlas_trampoline_latin`):
a 64-record advance table and, at `0x02120610`, the left-bearing duplicates of the
ZH-band Latin/digit cells (`utils/trampoline_latin.py`).  The trampoline cave's
advance-select routine at `0x0211A362` holds its address and the FAKE0 slot base
(−54852) as literals at `0x0211A388`/`0x0211A38C`.  The remaining 240 B up to the
briefing bank (`0x02120F10..0x02121000`, ledger pool `retired_atlas_labels`) hold
trampoline UI labels that outgrew their in-place JP slot
(`data/zh/placements/retired_atlas_labels.json`); 无ID能力 lives there so its ID can
use the ZH-band Latin glyphs, and its five literal sites are re-aimed by
`data/zh/ui.json`.

Hole A of the retired atlas (2026-12-07), file `0x11A39C..0x11C1FC` (7,776 B, no
pointer word into it, byte-identical to JP until then), holds two pools:

* the **renderB extension tier** (ledger pool `retired_atlas_renderb_ext`,
  `0x0211A3A0..0x0211B0A0`): the trampoline sends every slot < 2196 to renderB, but
  the JP renderB table (`0x02133F14`) ends at slot 2093, where `DICT_SYS` begins.
  The cave's cell-address step (`0x0211A2BA`, was `lsls r0,r1,#5; adds r6,r2,r0`)
  is a BL to the 24-byte routine at `0x0211A3A0`, which rebases slots 2093..2195
  onto 103 cells at `0x0211A3C0` (`utils/idcmd_names.py` `EXT_*`; unused cells blank);
* the **ID-detail overflow pool** (ledger pool `retired_atlas_idcmd_details`,
  `0x0211B0A0..0x0211C1FC`, 4,444 B): detail records that no longer fit the original
  pool (`utils/idcmd_details.py`), reached through the detail offset table
  (string = `0x020F9048` + u32[didx]).

Do not place this extension at the previous arena-lo `0x02348A00`: the game
loads `c3a.bin` directly into `0x02340000..0x02349584` during boot. A raised SDK
arena-lo cannot protect data from that fixed-address CARD read. The failed
candidate's live write hook identified the CARD store at `0x020A0AD6`.

### 4.3 Name / label / command data tables

| what | file | RAM / layout |
|---|---|---|
| **character DB** | `0xDCF18` | 563 records × 0x48; `+0x04` = name pointer (speaker nameplates, rosters). Script call `06 <u16 speaker_id>` selects the record |
| **unit master table** | `0xB94BC` | `0x020B94BC`, stride 0xD8, indexed by unit-type id: `+0x00` unit-name ptr; `+0x2C + slot*0x1C` = weapon[0..5] name ptr. Weaponless records (utids ~610–944) are pilot/faction identity labels and render renderA-DIRECT (must encode ≥2196-only). `master[679+n]+0x00` aliases `charDB[r]+0x04` (0xD8 = 3×0x48) |
| **ID-command table** | `0xEC994` | `0x020EC994`, stride 0x24, ~1,410 live records: `+0x00` name (battle-quote) ptr; `+0x08` summary ptr; `+0x0E` target enum (01=仅自身/03=敌队/09=全军); `+0x22` detail index (didx); `+0x23` condition bits (bit 0x02 → 地图, else 战斗中) |
| ID-command name accessor | — | `0x0200F2D0(obj, cmdID)` |
| ID-command detail offset table | `0xF9048` | 256 × u32; string = `0x020F9048 + offtab[didx]`; 3 NUL-separated segments; render accessor `0x02024CF4`; original JP effect pool `[0xF9449, 0xFC643)` |
| effect coefficient table ("efftab") | `0xEBC25` | stride 0x14 — the **source of truth** for effect text (D1/2=HP/SP回复, D3/4/6=命中率/回避/攻击 %, D5=反应 flat, D7=装甲 flat, D≥12 specials) |
| procedural stat numbers | — | coeff table RAM `0x02289F9C` (s16), digit/number formatter `0x0203E8F0`, symbol glyphs `0x0214BB50+`, stat mini-labels `0x14B1C5+` |
| info/ID panel builder | — | `0x0203F610`; stat-label pointer table `0x3FC30..0x3FC40`; info-panel pool `0x3FF30` |
| value-3-ink LUT patch | `0x14510` | `strb r2→r1` — un-hides colour-index-3 ink on the stat panel (needed for 射击/反应/指挥) |
| ID-ability getter | — | `0x02098DC8`; character table has **501 entries** — out-of-table charIDs must clamp to 0 (无ID能力); bounds-check cave @ `0x18F600` |
| pilot name arena | `0x18E47E..0x18F47E` | the ONLY store the affinity/nameplate readers accept (they reject high-RAM pointers) |
| resident cave runs (proven zero in JP) | — | `[0x18F615, 0x18F821)` ID-ability names; `[0x190030, 0x190870)` + `[0x1945D0, 0x194850)` relocated summaries/details (**⚠ ≥ 0x02190000 — summaries/details/weapon names ONLY, never unit/pilot names**, see below); pool regions `(0x18BBE2, 0x18BDB4)`, `[0x18BF7A, 0x18CB5C)`; the 欠番 pair-row core `[0x187AD7, 0x187B90)` (bark rows 177/178, hosts the row-238/511 vacation); relocated-name band `[0x02180000, 0x021A0000)`. **⚠ the second run was historically listed as `[0x1945B3, 0x194852)` — both edges over-claim LIVE develop-grid bytes (lo = high byte of row 180 col 1 = the Qubeley anchor; hi = row 201 col 0): only the id-hole interior rows 181..200 is dead (fleet errata R8/R9, 2026-07-19).** **⚠ "zero in JP" ≠ free (LESSONS C8/G10): a zero span is dead only if no consumer indexes into it — EVERY one of these runs below `0x190870` is interior zero space of the bark id-map (next row): a run is usable only row-by-row under that table's cid-liveness rule** — gates `placement_span_safety` + `bark_map_row_liveness` |
| **bark id-map (owner of ALL sub-0x190870 cave runs)** | `0x183B3C..0x190870` | u32[572 rows × 23 cols] at `0x02183B3C` (sole base literal @file `0x64700`): `cell = map[cid*23 + col]`, value = 1-based rank into the offsets table u32[0x1C9E] @ `0x0217C8C4` → (off,len u8) record read of `0.bin`. Sole accessor `0x020646F4` **u16-truncates every cell** (bytes 2–3 architecturally dead); row = the battle slot's pilot cid (`0x0227DCF2[slot]` ← `u16[0x02289F92 + 0x34*charslot]`, writer `strh 0x0200F744`). **A cell is live iff its row's cid can occupy a battle slot.** The complete cid domain (all 11 `0x0200F744` callers traced; freezeproof audit W 2026-07-19): stage setup records (cid @+4, stride 0x14 @+0x1C of every `_STG`), per-stage roster-availability tables (stage header[0x14], 101 recs × 0x24 = 3 story-variant subs × 0xC, cid @sub+0), the 97-pair roster init map @ `0x192DA8` (**includes 欠番-named cid 238 at slot 91**), the story-swap table 70 recs × 0x1C @ `0x118F58` (+4 old / +6 new cid; consumers `0x02099A5A/0x02099F7E`), the BtlS_Crea demo table, and event-VM native `0x80` = `0x020301F8` `set_pilot_cid(pop,pop)` (zero static call sites in shipped scripts; worst case is a bounded bark garble — rank ≤ 0xFFFF keeps the offtab read in mapped RAM, len is u8, record parser header-checked). **Col 0 is dead for every row** (all five bark call sites `0x02061EEC/0x0206216A/0x020622BE/0x02062A1C/0x0209730A` pass col 2..0x16; col 0 zero in all 571 JP rows). Rules for placements: never change the low half of a JP-nonzero cell; never write cols 1..22 of a deployable-cid row (v1.x squatted rows 238 + 511/コンスコン were vacated 2026-07-19 into rows 177/178). Gate: `bark_map_row_liveness` (recomputes the cid domain from the candidate ROM itself, image-level) |
| **battle knock-anim geometry (LIVE despite zero cells)** | `0x190870..0x190C00` | s16 knock-away flight vectors `0x190930..0x190967` (consumer `0x0206A6E4`: anim obj `0x022806EC`+0x58·n, adds facing-signed into battle-sprite struct `0x021BBBB4`+0x30·n pos +0xA/+0xC); s8 shake deltas `0x190968..0x1909A7` (consumers `0x02069D8C/DB8` → sprite X/Y `0x021BBBBE/C0`); thumb fn-ptr array `0x1909A8..0x1909FB`; more s16 geometry after. JP zeros here MEAN (0,0) — three v1.2 strings planted at `0x19095D/0x190979/0x190999` flung crit-survivor sprites ~20k px off-screen (the 暴击-vanish bug; fixed 2026-07-19, band gate-forbidden) |
| **`BtlS_Crea` title attract-demo deployment table (LIVE despite zero cells)** | `0x190BFC..0x19175C` | 14 records × 0xD0 at `0x02190BFC` (allocator error string `Memory overflow in BtlS_Crea` @ `0x1B6194`): record = 4-byte header (b0→`0x0227DCE8` u16, b2 = scenario id → `0x0209E9EC`) + 6 deployment sub-records × 0x22 (`+0` flags→`0x0227DCEE[slot]` incl. bark-skip bit0 read by `0x02067A38`, `+2` u16 unit id → master-DB via `0x0201011C`, `+4` u16 cid → bark row `0x0227DCF2[slot]`, `+0xB` u8 weapon count = **strb loop bound**, `+0x8..0x20` per-weapon/stat fields). Consumers: title idle state machine `0x02000CA6` → `0x0207E220` (demo group = cycle byte `[0x0227CBE0]`&3 → bounds u8[5] {0,4,8,11,14} @ `0x021B618C`; base literal @ `0x7E2A0`, `muls #0xD0`) → `0x0207E424` (**unconditional j=0..5 sub loop**) → `0x0207E2B0` (field copy into the live battle-unit arrays incl. the weapon `strb` loop). JP zero sub-records MEAN "empty deployment slot" — 49 v1.2 strings planted at `[0x190C14,0x191400)` corrupted unit-id/cid/flags/loop-bound fields and HUNG the attract demo (top screen permanently black, input dead ~78 s after title; relocated 2026-07-19, the FULL table `[0x190BFC,0x19175C)` gate-forbidden — records 10..13 past 0x191400 and the rec-0 head are equally live, fleet errata R8/R9/R10; audit /tmp/spanaudit + /tmp/reloc_fleet) |
| **develop/family grid (LIVE despite zero cells)** | `0x192F30..0x194E90` | 251 records × 0x20 = 16 u16 cols at `0x02192F30`; accessor `0x0202D294` = `ldrh [base + row*0x20 + col*2]` (~49 call sites, **no u16-truncation slack — every byte of a queried row is live**); row id = master-table field `+0x04` (getter `0x020101E8`), col = `+0x06` or constants (1/3/5/6/7/8/0xC/0xD/0xE) or stage-record fields; col 1 = family-anchor utid, cols 12/13/14 = variant-sibling slots read **unconditionally** by the develop/exchange UI cluster (`0x02035D88..`, callers `0x0203585A/0x0203671C/0x020368B4/0x02036D06`), col 7 via `0x02018972`. Unit-referenced rows: 0..180 and 201..250; rows 181..200 = `[0x1945D0,0x194850)` are an id-hole (no master `+0x04` value 181..200 exists) = the ONLY allocatable interior. **Row 180 `[0x1945B0,0x1945D0)` = the Qubeley lineage (utids 175/176/177): three shipped v1.2 strings paved its cols 2..15 (col 12 read back as utid 0x38) until the 2026-07-19 rescue moved them to 欠番 bark-row tails; rows 0..180 and 201..250 are now gate-forbidden bands (fleet errata R8/R9)** |
| **name-pointer band limit** | — | **Unit-name (`master 0xB94BC +0x00`) and pilot/character-name (`char-DB 0xDCF18 +0x04`) pointers MUST resolve `< 0x02190000`.** The 出击/deploy unit-name path HARD-FREEZES (data abort) and the affinity/nameplate reader renders BLANK on a name pointer `≥ 0x02190000` — i.e. the `0x0219..` resident sub-band and the autoload pools (`0x0232..` pool A, `0x023E..` pool B). Proven: 816 name ptrs `< 0x02190000` render fine (52 still at the JP pool `0x020B..`, 763 relocated to `0x0218..`); every ptr at `0x0219..` froze/blanked (the v1.1 卡碧尼Mk2 deploy-freeze). Effect summaries/details and weapon names use lenient accessors and MAY exceed `0x02190000`. So a unit/pilot name that needs relocating goes into a proven-safe zero run **below `0x190000`** (e.g. `[0x18870C, 0x18BBE2)` dead ID-table gaps — where 446 shipped caves already live — the pilot arena, or the `0x18B..` pools), never the `0x190030/0x1945D0` caves or pool A/B. Pre-existing JP dummy (欠番) records carry out-of-RAM junk (`≥ 0x02400000`) that is never dereferenced. Gate: `name_pointer_band` (`test/run_static.py`). |
| **unit resource-id table (LIVE despite zero rows)** | `0x1B1FA8..0x1B3BA8` | u32[256 families × 7] at `0x021B1FA8`; reader `0x02011E48(fam_src, base)`: `fam = (utid−1)/3+1` for utid ≤ 631 else `utid−420`, `id = base + 7*fam`, value → resource-pack word `u32[0x0216BCD4 + val*4]` via `0x0201F678` (~83 BL callers; the wild-address `ldr` at `0x0201F67C` is THE hangar-処分-detail / battle-load abort site). **JP-ZERO rows = 予備-family sentinels (fams 204..210, 250..252 = utids 610..630, 670..675 zone) that the panel/battle loaders still read** — four render-fix caves parked on those zeros turned code bytes into wild resource ids (agent B FAIL#1: utids 610–630/670–671 data-abort on the 処分 detail render; caves relocated into the dead atlas 2026-07-19, band gate-pinned byte-exact by `bark_map_row_liveness` rule 5). Beyond fam 255 (`0x1B3BA8+`) the JP image holds dev strings — a JP-latent overread zone for utids > 675, which never reach the panel (676+ master slots are charDB aliases / non-units) |
| dead SJIS dev strings | `0x1B3E22..0x1B6DA0` | debug text up to the payload boundary — the classic code-cave donor (`0x1B3E7C`, `0x1B3FC4`, `0x1B3E40`…). **⚠ NOT uniformly dead** (LESSONS C6): the OBJ-text **number-format strings** `"D4"` @`0x1B3E90` and `"/D4"` @`0x1B3E94` are LIVE — referenced from literal pools `0x23640/0x23648/0x240A8/0x240B0` and passed to the OBJ-text drawer `0x02013BE0` by the battle focus-plate composers (`0x02023544/0x02023582/0x02024022/0x02024056`, HP cur @x=176 / `/max` @x=208); paving them blanks every focus-plate HP readout. Other strings' printf-pool refs (`0x22EA0..0x24470`) feed only the compiled-out debug printf `0x020A3ECC` (dead; recorded in `code_patches.json` `_paved_ref_allowlist`). Gate `patch_literal_safety` audits every cave placement — from `code_patches.json` AND `raw_regions.json` — against the whole-image reference scan; gate `hp_format_liveness` additionally pins the built image directly: the four consumer literals byte-exact JP and `"D4\0\0/D4\0"` live at `0x1B3E90` (invariant form of PR #11's regression test; the strings sit inside a parity-allowed cave window and the literals are legal repoint targets, so no other gate sees a re-pave) |
| parts NAME offset table | `0x16B474` | count `0x2A` @ `0x16B470`; offtab[0..39] `0x16B474..0x16B510`; sentinel [40]=`0x1A0` @ `0x16B514`; accessor `0x0200F910` returns `base[(idx+1)]` = offtab[idx]; `b6e.bin` is boot-loaded at RAM `0x02377C38` (0x1A0-byte buffer, b6f follows at `0x02377DD8`), `ptr = 0x02377C38 + offtab[idx]` (wrapping add) at every reader except the unit-detail parts lines `0x02039D94`/`0x02039DBA`, which load their own copy to `*(0x021B1E20) + 0x4000`; the ZH build moves all 40 names to pool A (ledger `hangar_names`) and re-points those two base loads (`0x39DA4`/`0x39DCA`) at the cave `0x0211C534` (`r5 = 0x02377C38`) |
| parts CAPTION offset table | `0x16B518` | same `[count][offsets]` shape; accessor `0x0200F900` returns `0x02377DD8 + word` (wrapping; b6f's boot buffer, 0x790 B), so the ZH build aims translated captions at pool A |
| cut-in (1dc) offset table | `0x16EEA8` | 943 × u32 record offsets; sentinel @ `0x16FD60`; 1dc byte-size ref @ `0x16C444` (= `0x6CCC` in the shipped ROM). Growing 1dc REQUIRES rewriting all three |
| 1db (ID-command labels) offset table | RAM `0x0217716C` | 257 × u32 (`table[16]=0x190` → 持続 record) |
| 1da (ID-ability labels) offset table | RAM `0x021775C8` | 129 × u32 |
| 1df offset tables | RAM `0x02176DB8` / `0x021781A4` | special-ability records; 1df RAM-resident base `0x0235992C`; drawer `0x02055AB4` (2 lines @ tile rows 0x14/0x16, tile_x 3, map `0x0620F000`); one arm9 list ref `0x178278`. Line fetch = byte-wise scan to the k-th `00 03` stop with NO record-end bound (LESSONS D8: JP topology 2 stops/record is load-bearing); per line ≤26 glyphs / 208 px (draw via `0x02012EFC`) |
| 1e0 (special-defense desc) | RAM base `0x023594EC` | offtab arm9 `0x02178134`; drawer `0x02055BD8` (3 lines @ tile rows 0xC/0xE/0x10, same box); number code-drawn by `0x020559D4`; JP topology 3 stops/record. Units with no defense take the static-label path (`0x02055CEE` → label `0x14AE47`), not the 1e0 drawer |
| special-defense type-name pool | `0xB6E6A` | `0x020B6E6A` (Iフィールド etc.); name/quote arena `0x020B5xxx–0x020B7xxx` (primary-dict-encoded, strings shared) |
| bark format processor | — | `0x02065750`; token-truncation fix: veneer @ `0x6588E` → cave @ `0x190014` |
| briefing (作戦内容) table | `0x1985A4..0x1A626B` | record table; ZH text blobs live in pool B (`0x02121000`); viewer decode_run tail hook @ `0x1330E`, return-fixup global @ `0x18F47C` |
| captain badge tiles | — | `388.bin` BG tiles (graphics); force-HUD `478.bin`; terrain `48a.bin` (see §1 table) |
| squad sub-menu | — | the labels are ordinary pack `216.bin` (LZSS chars + BG map parts), translated with `build/generate_pack_labels.py`; the custom expander noted earlier (pc `0x020A0A86` → transient buffer `0x023B7000`) does not need to change for them |

### 4.4 Stage engine / script VM / progression

| what | file | RAM / notes |
|---|---|---|
| stage descriptor table | `0x175560` | 101 records × 0x34, one per `_STG` file; word[0] = `0x0232C800` for every stage (single fixed load buffer). The load-list/battle-header prefix/title pointers at `+0x0C/+0x10` and chapter-card prefix/title pointers at `+0x1C/+0x20` are all retargeted to reviewed Chinese strings in pool B. The generic free-battle fallback pointer `0x0214B00B`, used outside those records, is separately retargeted at file sites `0x32550/0x3B098/0x8540C` to the shared `自由战斗` save-slot payload |
| battle terrain-page chapter header | `0x3AEB0` | `章节` is moved from x=16 to x=32, filling the 24 px field before the chapter code at x=56. Every save-list/battle prefix keeps the stock compact renderB identities for ASCII digits/letters instead of 12 px ZH clones; this covers numeric, SP, X, TR and FB codes, and the JP dash code `−−` of the two tutorial stages (renderB 338) without overlapping the later number-field clear or the title. The shared title starts at x=96 with a hard 10-glyph cap and `回` starts at x=216. |
| stage load buffer | — | `0x0232C800`, size `0x13800` (79,872 B), ends `0x02340000`. Whole `_STG` file is read here verbatim |
| resident stage context | — | ptr @ `0x0227D444`; `[+4]` (= `0x0227D448`) holds the buffer base; `header[8]` = the name table |
| stage name-string reader | — | `0x0202E838` (`ldr r4,[r2,#4]` @ `0x0202E850` — the instruction behind the alignment crash) |
| dialogue/event script opcode dispatcher | `0x9EBAC` | `0x0209EBAC` |
| event-script VM (cutscene/ending driver) | — | ctx @ `0x0227CD0C` {+0 IP, +4 callstack, +8 jump-table base}; dispatcher loop `0x02032060`; opcode jump table `0x0203207E` (26 opcodes); JUMP handler `0x020323F8` (reads a 4-byte ABSOLUTE target); read-opcode leaf `0x0203248C` |
| mid-stage demo object setup | — | `0x020A2070` (event object @ BSS `0x0227FCF8`); FS/memcpy cluster `0x020A2000..0x020A3900` (memcpy `0x020A37A8` / `0x020A38C0`) |
| current stage id | — | halfword @ `0x0227CC48` (35 arm9 literal refs). NB `0x0227CE55` is the stage *selector* (a different field) |
| free-battle (索敵) counter | — | byte @ `0x0227CC80` (5 literal refs; capped at 7 by the increment) |
| post-battle unlock handler | — | `0x0202AAFC` (increment @ `0x0202AB2C`, decision call @ `0x0202AB3C`); decision fn `0x02032690..0x020326FE` (maps (stage, counter) → next stage); backstage check caller `0x020324BA`; unlock setup `0x0202AC70` |
| free-battle threshold patch sites | `0x326A2 / 0x326AC / 0x326B6 / 0x326CA / 0x326DE / 0x326E8 / 0x326F2` | JP `cmp r5,#3/#4; bne` → shipped `cmp r5,#1; blo` (`01 2d 00 d3`) — the owner-requested "1 free battle unlocks the next special stage" gameplay patch (all seven gated transitions) |
| Eternal carrier-capacity stat | `0xDAFF1` | unit master table `+0x0D` u16 (utid 639): JP `2` → shipped `6` — owner-requested gameplay data edit giving the Eternal the standard 6-unit warship capacity. Spec/default only: an existing save keeps its baked per-group slot allocation (edit the save too for already-owned Eternals) |
| post-clear Kamille CID guard | setter `0xF744`; cave `0x11C4B0` | common setter detour preserves earned normal-Hyper CID 44 only for slot 16 when post-clear reconciliation requests the default CID 43; all other slot/CID writes replay the stock `strh`. Live state table base `0x02289F92`, stride `0x34` |
| post-clear Jerid roster row | `_STGSP7S.bin` `0xB78` | lone original-ROM baseline typo CID 82→84; adjacent earned Turn-X CID 85 and selector flag `0x4F` remain byte-identical. SP4S–SP6S already use the correct 84/85 pair |
| stage-id examples | — | `0x1A`=11SP, `0x35`=24a, `0x36`=24b, `0x3A`=SP2b, `0x3B`=SP3a, `0x3C`=SP3b, `0x3D`=SP4a, `0x3E`=SP4b, `0x3F`=SP4s, `0x47`=SP7b |
| BackStage 一覧 cursor row | — | byte @ `0x0227D059` (row ≠ charID on partial rosters!) |
| parts inventory | — | `0x0227CDDC` (active at save-load) |
| crash signature | — | BIOS abort spin @ `0xFFFF0104` (sometimes `0xFFFF0108`); data abort with sp(abort)=0 double-faults into a permanent loop |

### 4.5 Trampolines / caves shipped in the final ROM (why those bytes differ)

The head of arm9 (< `0x1B6DA0`) differs from JP in ~79k bytes across ~3.8–10k regions. They
fall into these classes (each must be reproducible by the build):

1. **Patched literals** — atlas ptr `0x1315C`, arena-lo `0xA48F8`, ModuleParams `0xB0C/0xB10`.
2. **Translated data pools in place** — char-DB names, master-table names, ID-command
   names/summaries, detail pool, label arenas, alt-dict entries, briefing table.
3. **Repointed pointer words** — table entries retargeted at relocated strings (resident
   caves / pool A / pool B).
4. **Code patches** (small, each with a documented why):
   * render-dispatch trampoline @ `0x11A2A0` (slot ≥2196 → renderA);
   * value-3-ink LUT `0x14510`;
   * engine-B r7 clamp trampoline @ `0x12C4A` → cave `0x1B3E22+` (affinity ghost / roster
     aliasing / info-panel strays; ctx-signature-gated);
   * engine-A clamp trampoline @ `0x1359A` → cave `0x11C1FC` (entered only through the
     `0x1B3F0C` chain with r0=width preloaded; OBJ copies ≥`0x58` px on tile-rows ≥`0xa`
     clamp to `0x50` — except dest tile-column 3 on ODD rows, the in-battle SPECIAL
     description rows, which cap at `0xD0`. The column gate is load-bearing: the in-battle
     ID COMMAND page issues full-strip compose copies at column 1 on the same odd rows,
     and widening those paves the neighbour panels — the 2026-07-21 战场情报 garble);
   * plot clip trampoline @ `0x12FE6` → cave `0x11C448` (list first-glyph bottom-strip clip;
     scoped: maps `0x06009800`/`0x0620F000` whole-map, maps `0x0600E000`/`0x0600F800` only
     with the exact (origin 0, stride8 13, height 2, style 3) Profile/tree signature, plus
     the exact EV-list (origin 0, stride8 24, height 2, style 3) guard at `0x11C51C` — the
     Profile-list / MS-development-tree / EV fixed-padding row wrap, adopted from PR #3 whose own cave address
     `0x1B3B54` sat on the LIVE unit resource-id table; supersedes the 36-byte `0x11C330`
     cave, itself **moved 2026-07-19 from `0x1B35F8`** for the same reason — `0x11C330..`
     is JP atlas bytes again; gate `glyph_row_clip` pins hook + full body);
   * parts-caption pad-clip @ `0x1326E` → cave `0x11C358` (moved from `0x1B3620`, same reason);
   * squad-panel ghost blank @ `0x12CCC` → cave `0x1B3FC4` (length-aware conditional);
   * browse auto-populate @ `0x0204A340` → cave `0x1B3E7C`;
   * 一覧 portrait decode-on-change @ `0x4A66A` → cave `0x11C3A8` (moved from `0x1B3670`,
     same reason; the 12x12 trampoline's support cave moved with it: `0x1B3B00` → `0x11C3F0`);
   * bark hi-byte un-consume veneer @ `0x6588E` → cave `0x190014`;
   * briefing viewer return fixup @ `0x1330E` + global `0x18F47C`;
   * ID-ability out-of-table bounds check @ getter `0x02098DC8` → cave `0x18F600`;
   * post-clear Kamille CID setter guard @ `0xF744` → cave `0x11C4B0` (§4.4);
   * free-battle thresholds (7 × 4-byte windows, §4.4);
   * the Eternal carrier-capacity stat word (`0xDAFF1`, §4.4 — gameplay data, not code);
   * the `_STGSP7S.bin` Jerid baseline CID word (`0xB78`, §4.4 — gameplay stage data);
   * renderB font slot 4 content = digit “3” (restored JP glyph — never repoint it).
5. **The appended tail** — atlas + pools + autoload list (§2/§3).

Anything outside these classes in an arm9 diff is a bug.


### Local TWiLight compatibility candidate (2026-10-03)

The supplied v2.16.0 nds-bootstrap dump has ROM-in-RAM enabled and FNT/FAT
cache disabled. Its first ROM preload maps into the main-RAM mirror backing
`0x023EC000..0x023FC000`. The historical high pool B overwrote the FNT/FAT
prefix in that window. This is distinct from the loader's optional `03700000`
FNT/FAT cache. Moving pool B to `023D7000` also fails because it overlaps
ARM7's resident code and data at `0x023C0000..0x023D8D14` (§2.1). The local builder instead reserves file `121000..12B3D8` in the retired
JP atlas (`11A2A0..12D770`), preserves the bank bytes and offsets, retargets all
consumers, and removes the high-RAM autoload. Donor ownership is in the ledger;
the builder rejects other writers/allocations and the static gate requires zero
preload-window overlap. Static checks and py-desmume are separate from actual
TWiLight/DSi/3DS acceptance, which remains pending.
