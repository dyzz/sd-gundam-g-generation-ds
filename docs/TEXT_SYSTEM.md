# TEXT_SYSTEM — byte-level text format, fonts, dictionaries, budgets

Everything visible in this game (dialogue, barks, cut-ins, names, labels) flows through one
custom text encoding and two fixed-cell fonts. This document is the codec spec plus the
rendering model. Addresses referenced here are catalogued in `ROM_STRUCTURE.md`.

---

## 1. The byte grammar (one codec for the whole game)

A text stream is a byte sequence. Decode rule per byte `B`:

| pattern | meaning |
|---|---|
| `B < 0xE0` (1 byte) | **single-byte code** — indexes the low 224 glyph slots directly. Sub-ranges: `0x00` terminator/pad (a standalone `0x00` inside a block = soft page-break "▼"; `00 00` = end of block), `0x01` control/blank cell (also the leading filler in some layout-locked blocks), `0x02 =、`, `0x03 =。`, `0x04 =・/·`, `0x05 =？` (values are per the render path — see §3 pitfalls), `0x09 = '…'`, `0x15` is the dialogue-block *opcode* in stage scripts (never emit it inside text), `0x15..0x85` kana, `0x86..0xDB` ~150 narrow "renderB-shared" hanzi that are identical in JP and ZH (我来方事先…), plus digits/Latin/punctuation |
| `0xE0 ≤ hi < 0xF0` + `lo` (2 bytes) | **glyph token** — atlas slot = `((hi<<8)|lo) − 0xDF20` (equivalently `((hi−0xE0)<<8 | lo) + 224`). Covers slots 224..4319 |
| `0xF0 ≤ hi` + `lo` (2 bytes) | **dictionary macro reference (F-ref)** — entry index = `((hi<<8)|lo) − 0xF000` into the active dictionary; the decoder recurses into the entry's payload (depth-capped in tools; the JP data nests) |

Notes:
* Token/terminator scanning must be **token-aware**: a 2-byte token whose low byte is `0x00`
  or `0x15` would otherwise be misread as a separator / block start. The shipped encoder
  simply **refuses** to emit any token with low byte `0x00`/`0x15` (pick different wording).
* The JP text is heavily F-ref-compressed. The translation is (by final policy) **direct
  atlas-coded** — no ZH text uses F-refs.

## 2. Dictionaries (compression macros, not fonts)

Two dictionaries, both `u16[4080] offsets || payload` structures inside arm9; selected by
the table at `0x0216B868` (`[+0]` primary, `[+4]` alt):

| dict | RAM | role |
|---|---|---|
| **primary** | `0x021444B4` | system compression macros (pilot-name F-refs among them). ⚠ combat-critical: clobbering it freezes; treat as read-only |
| **alt** | `0x0212D770` | the canonical *name* store — pilot/unit/faction name macros (e.g. one entry = アムロ) — **and the table the message window expands through**: stage dialogue, barks and cut-ins all reach `MsgWin_DrawText` (`0x0202BC74`), whose body `Text_ParseString` resolves F-refs here. Measure those lines with this table (the older "JP reaches 21 cells" figure came from measuring them with the primary table; with this one the JP maximum is exactly 18). Entries are referenced from data files and code; safe to re-encode entry payloads in place (byte-budgeted) |

**Each dictionary belongs to one font path** (verified on the JP ROM, 2026-12-09): `DICT_SYS`
entries are renderB-encoded and serve mode0 readers (pilot names expand to アイナ・サハリン,
battle effects to NT / HP / 50); `DICT_TEXT` entries are renderA-encoded and serve mode1
readers (mission conditions expand to 敵部隊の撃破, コンペイトウ宙域; the library weapon list to
ハイパー, in ZH 超级).  Read a macro through the other dictionary and it decodes to noise.
The extractor (`utils/extract/system_text.py`, walkers) and the pixel oracle
(`test/render_oracle.py Oracle.expand_for`) both pick it by surface: `bank` → DICT_SYS,
`stage` → DICT_TEXT.

A macro expands to a glyph sequence (possibly nested). Width and expansion computations must
expand F-refs recursively or JP lines get mis-measured (see §6).

## 3. Fonts and render paths

Two fixed-cell fonts; **rendered width = glyph count × advance** (no proportional metrics):

| font | location | cell | advance | consumers |
|---|---|---|---|---|
| **renderA** — CJK atlas | RAM `0x023027A0` (relocated autoload payload) | 12×12 px, 2bpp, **36 B/slot** | 12 px | dialogue, cut-ins, nameplates, all translated CJK |
| **renderB** — UI font | in-arm9 `0x02133F14` | 8×16 px, **32 B/slot** | 8 px | JP UI labels, digits, kana, narrow shared hanzi |

**The atlas**: 4,320 slots × 36 B = 155,520 B (`0x25F80`). Slots **0–2195** are the original
Japanese glyphs (the JP in-image atlas had exactly 2,196); slots **2196–4319** are the added
Chinese glyphs. The charmap (char ↔ slot, in the build data) is the single source of truth
for encoding; slot bitmaps in the ROM are the single source of truth for decoding (see
`LESSONS_LEARNED.md` D1). There are two encode tables, one per render path: renderA
(`two_byte_zh`, any band) and bank (its ZH-band part), because a slot < 2196 is a
different glyph on renderB (§3; `utils/text_codec.encode_tables`).
`two_byte_zh` is one cell per character, laid out canonically by
`build/relayout_renderA.py` (2026-12-09): the **ZH band** (from 2196) holds every
character a trampoline reader draws and every non-hanzi (177 today), plus the
mode1-only hanzi that already live there (1,071), packed without a hole (non-hanzi
first, then hanzi in code-point order; tokens with low byte 0x00/0x15 skipped) with
the free cells in one run above; the **renderA-only block** (JP band, 755..2195
today) holds, in code-point order, hanzi only mode1 readers draw, in the highest
JP-band cells no text draws as a JP glyph: it ends at 2195 right under the ZH band, so
the whole table is one run (block + ZH band), with its two headrooms at its two ends
(free ZH cells above, free JP-band cells below).  The two bands draw the same on the
mode1 path, so a mode1-only hanzi keeps the band it is in; only a new trampoline use
moves a character (into the ZH band), or a band with fewer than 860 free cells
(`ZH_FREE`, what the English edition needs), which sends mode1-only hanzi to the
block.  The block's only holes (42) are hazard slots
and cells original JP text still draws.  A *use* of the table is a mode1 string or
token, a painter's label or a ZH-band token of a label pool
(`relayout_renderA.usage`); an annotation beside a `payload_hex` and every renderB
string (names, gallery, description banks, hangar parts, name lists) is none, and a
character without a use is unregistered (2026-12-10: 17 characters only renderB names
used).  Every registered hanzi is drawn from **GameHanFont 12px**
(kiler398/GameHanFont @ `8704b7a`, `glyphs/12px/fullwidth.txt`, SIL OFL 1.1,
`data/font/OFL-GameHanFont.txt`; its hanzi are Fusion Pixel 12px, `data/font/OFL-FusionPixel.txt`).
A hanzi outside its GB2312-1 set (Japanese forms such as 機 議, rare characters such as
邂 逅) is rasterized from the Fusion Pixel 12px zh_hans TTF, which gives the identical bitmap
for every character the two share. The glyph is lifted one row into the 11x11 design box
at the cell origin and carries the original Japanese raster grammar: stroke pixels =
value 1, plus a bottom-right L-shadow (value 2) equal to the stroke dilated one pixel
right/down/down-right (rule verified on 2194/2194 original glyphs). Kana, Latin, digits and
punctuation keep their original-game cells. `build/regenerate_gamehanfont_atlas.py --fusion
fusion-pixel-12px-proportional-zh_hans.ttf` (`--ghf fullwidth.txt` is optional) rewrites the base atlas
(every registered hanzi cell from the character; non-hanzi cells byte-exact from
`data/font/nonhanzi_cells.json`; every unregistered JP-band cell = the JP ROM's cell;
free ZH cells blank) and
records hashes and the Fusion-fallback list in `data/font/gamehanfont_cells.json`
(`--check-atlas` re-verifies them without the fonts); the `glyph_style_uniformity` static
gate enforces the grammar on every slot. Use that generator for any new glyph or the
weight/baseline mismatch is visible on screen.  A new character is registered at a free
cell, then `build/relayout_renderA.py BUILT.nds --jp JP.nds` re-packs the table and
re-aims every payload token in text regions only — stage script blocks after a
`33 02 00 0x` window command / a block end (never bytecode), `event_text.json` inline
lines (a briefing pointer line holds a pool-B address, not text:
`text_codec.iter_event_lines`; the 2026-12-07 mode1 move rewrote 14 of those addresses,
gate `briefing_pointer_targets` now pins them) — asserting every region decodes the same
before and after.  It replaced the three glyph layers (`stage_title_glyphs`,
`bio_glyphs`, `mode1_glyphs`, retired 2026-12-09) and the `two_byte_zh_bank` side table;
`python -m utils.capacity` reports the free cells.

**Render dispatch**: the drawer (`0x02013220`) picks renderA or renderB per string context
(ctx+0x64 bit0). The renderB glyph fetch routes through the **trampoline** at `0x0211A2A0`
(installed in the dead space where the in-image atlas used to live):

```
if slot >= 0x894 (2196): render via renderA from the 12x12 atlas   ; ZH glyphs
else:                    glyph = renderB_font + slot*32            ; original JP UI font
```

Atlas advance on the trampoline is **slot-conditional** (the cave's advance-select
routine @0x11A362, `utils/trampoline_latin.py`): every ZH-band Latin letter, digit and
`% + - ( )` (44 slots: `V` 4024, `S` 4222, `2` 4159, `(` 4156 …) draws a
**trampoline-only duplicate** of its cell whose ink starts in column 1 (the renderB
left bearing) and advances **ink width + 2** px (bearing + ink + shadow column; the
next glyph's bearing is the blank).  So `VSBR`, `V2`, `NT等级5`, `F91` read at renderB
pitch instead of `V S B R`.  Every other atlas slot advances 12 px.  The routine looks
the slot up in a sorted `(u16 slot, u8 advance, u8 0)` table at RAM `0x02120500`
(ending `0xFFFF`); on a hit it passes `FAKE0 + index` as the slot, and
`0x02013108`'s `atlas_base + slot*36` (32-bit multiply, FAKE0 negative) lands on
the duplicate cells at `0x02120610`.  The shared atlas cells keep the original game's
columns for renderA-direct surfaces (dialogue, flat 12 px).  The duplicates exist because the
pixel writer `0x02012FE4` also writes empty pixels when ctx+0x64 bit 1 is clear, so
drawing the shared cell further left could erase the previous glyph's ink.
`trampoline_latin.layout()` (`slot -> (shift, advance)`) feeds
`test/render_oracle.py`, `test/run_static.py` and the
攻略.html JS renderer (`TRAMP_LAT`); gate `trampoline_latin` proves the ROM's cave
literals, table and cells match it.  The Latin cells themselves are the original game's
12×12 dialogue-font (renderA) glyphs, copied cell for cell: 1px strokes, caps and
digits 10px tall, top-aligned with the hanzi (JP Latin inks rows 0..9, hanzi 0..10).
Never move them vertically: dialogue still draws `1 2 3 D I M S` from their one-byte
JP cells, so a shifted ZH band shows as `+20%` with the `0` a row below the `2`.  `E` and `-` have no JP atlas glyph and are drawn
in the same grammar; the narrow ASCII parens keep their cells.  They live in the atlas
layer `data/font/latin_glyphs.json` (all surfaces, `jp_slot` = source JP atlas slot),
generated by `build/generate_latin_glyphs.py --jp <JP ROM>`; gate `trampoline_latin`
checks every `jp_slot` cell against the JP atlas.  The save/load screen's `SP` label
(`c34`, `"advance": "proportional"`) is painted with the same layout.  Latin in a
trampoline label is written with these ZH-band glyphs, not the renderB-native ones
a JP dictionary macro would draw (F003 = renderB `ID`, 12px tall and serifed next
to 11px hanzi): 无ID能力 spells I/D out and was re-homed to make room.

This one hook is why Chinese renders on every "renderB-path" screen. Three practical
consequences:
1. **renderA-DIRECT surfaces** (combat/dialogue nameplates; identity records in the master
   table) fetch EVERY slot from the atlas — text there must be encoded ≥2196-only, or
   renderB-shared token numbers render unrelated atlas glyphs.
2. **Slot spaces differ between the fonts** (renderA slot 4 = '·', renderB slot 4 = digit
   '3'): never move glyphs between fonts by slot number; encode punctuation with the byte
   values the original JP used on that surface.
3. renderA has **no bounds check** — an out-of-range slot reads past the atlas and renders
   pixel noise ("sparkle"); the charmap consistency gate exists for this.

**The critical literals** (all catalogued in ROM_STRUCTURE.md): atlas base `0x1315C`
(→ `0x023027A0`), renderB font base `0x1321C` (must stay `0x02133F14`), decoder branch
`0x1322C` (must stay `11 d1`).

**The definitive per-surface table** (established empirically — on-screen garble
reproduction + shipped-byte analysis; enforced by `bank_onebyte_regression` and
`offline_coverage` gates, modeled by `test/render_oracle.py`):

| surface | path | one-byte codes |
|---|---|---|
| stage dialogue (`data/zh/stages/*`) | renderA-direct | safe (atlas low slots) |
| barks (`data/zh/files/barks/*`) | renderA-direct | safe |
| cut-ins (`1dc.bin`) | renderA-direct | safe |
| library banks (`324/c4b`), bark weapon names (`31e`) | renderA-direct | safe |
| hangar parts (`b6e/b6f`) | **trampoline** (mode0, DICT_SYS macros; `utils/extract/walkers.parts`) | renderB only: `zh` is renderB text (`utils/renderb_names.encode_bank`), encoded at build time; the 予備 spares keep their JP bytes. Captions (5 lines × ≤10 codes) do not fit b6f's fixed 0x790-byte boot buffer: `build/encode_renderb_names.py` packs them into the ledger's `hangar_captions` block of pool A (`utils/renderb_names.caption_layout`) and the build re-aims table 0x16B518 (getter 0x0200F900 returns 0x02377DD8 + word, wrapping); gate `idcmd_name_glyphs` (5c). The 40 names (b6e's 416 JP bytes are full) go to the ledger's `hangar_names` block (`utils/renderb_names.name_layout`), table 0x16B474 re-aimed from b6e's base 0x02377C38; the unit-detail parts lines, which read a heap copy, are re-pointed at that base by a code patch; gate `idcmd_name_glyphs` (5e) |
| briefing blobs (`data/zh/placements/briefing_blobs.json`) | renderA-direct | safe (0x09 '…' padding is canonical) |
| idcmd detail pool (`data/zh/placements/idcmd_detail_pool.json`) | renderA-direct | safe |
| event text blocks | script/pointer records | n/a (text fields are annotations) |
| battle effect banks (`1da/1db/1df/1e0`) | **trampoline**, mode0 only (`SkillDesc_Draw`, `StatusScr_Draw*`, `BstgList_DrawIDCmdText`, `BstgS_UnitInfo_Draw*`) | renderB only: `zh` is renderB text in the notation of `utils/renderb_names.encode_bank` (name-face hanzi, native kana / Latin / digits, `{00}{03}` line break, `{NN}` / `{SLOT:n}` a native glyph the encoder does not pick) and `zh_hex` is its encoding, written verbatim (a `{00}` before a line break is padding the reader skips); records are packed through both arm9 table copies and a file keeps its JP size (the status screen loads the four back to back into fixed slots of the bank-E scratch `*0x021B1E20` = 0x06880000: 1e0 +4, 1df +0x444, 1db +0x1154, 1da +0x3558; in battle 1e0/1df are boot-resident), so the longest records live in pool A (`effect_bank_overflow`, `utils/renderb_names.bank_overflow_layout`) and each copy's word is the distance from its reader's base (`layout.EFFECT_BANK_BASES`; read back by `walkers.effect_bank_records`); gate `idcmd_name_glyphs` checks `encode_bank(zh) == zh_hex` and that no ZH-band glyph is left. Dictionary macros 375 觉悟 and 1000 气度 still expand to ZH-band |
| resident caves / ui names / battle name pool / post dict labels | **trampoline** | forbidden unless in the record's HEAD payload |
| **ID-command names** (`characters.json` `ids[].name.zh`, compiled by `utils/idcmd_names.py`) | trampoline, **renderB only** (8px advance, 8×12 name glyphs) | renderB-native punctuation/digits/Latin only (、。…！？『』（）・ー 1 2 3 D I M S); every Chinese character is a registered renderB slot (`data/font/idname_glyphs.json`), never a ZH-band atlas token (§5 ID-command names) |
| **pilot / unit / weapon names, ID-command summaries, pilot-skill names, special-defence names, mode0 labels** (char-DB +4, master table +0 and weapon sub-records, IDCmdTable +8, skill table `0xFC648` +0, special-defence table `0xE71B0` +0 and its `g_SpDefNames` memcmp table `0x1B60DC`, the labels of `MODE0_LABELS`; `utils/renderb_names.py`; terrain names (`g_TerrainTable` `0xE6D70` +0; the system-text bank ones via `utils/system_text.py`), the save-list / battle-header stage titles (descriptor +0x0C / +0x10: their own strings in `atlas_tail_labels`; the chapter card +0x1C / +0x20 keeps an atlas copy), the 金手指 page labels (`cheat.c`, `TextWork_InitMode0`); plus every gallery string — the 54 EV titles, the 274 character / 239 unit profile-header names and the 28 series labels — which `utils/gallery_titles.py` encodes with the same `renderb_names.encode`, and the dev-tree / SE name lists `b40.bin` / `b74.bin` (`utils/system_text.RENDERB_FILES`)) | trampoline, **renderB only** — every reader is mode0: the speaker plate (JP `MsgWin_DrawText` inits it in mode0), `Pilot_GetIDCmdText` (ID list, 8 codes), `Pilot_GetSkillNameIfLearned` / `Pilot_GetLearnedSkillName` (配属 ID-ability column, level-up window) | same as ID-command names: registered 8×12 renderB slots + renderB-native Latin/digits/punctuation (ASCII `( ) +` draw as （ ）＋, `-` as the JP dash 338; a summary's `{SLOT:n}` stays native glyph n, e.g. ↑ 2034, % 2022); payloads re-encoded in place by `build/encode_renderb_names.py`, byte-checked by gate `idcmd_name_glyphs`. An entry qualifies only when every pointer site aiming into it is one of these fields; entries another reader also reaches (ui.json ability labels sharing 月光蝶 / 光之翼 / DG细胞, MS-ability and label sites) stay ZH-band |

The renderB 8×16 charset (all 224 one-byte slots, kana ordering, the +4/+5 敵-skip
alignment law, punctuation tail) is catalogued in `data/renderb_charset.json` — decode
trampoline bytes with THAT table, never with the renderA charmap (the JSON `text`
fields of trampoline banks are renderA NOTATION, not what the player sees).

The speaker plate parses the char-DB name in mode0 exactly like JP (height
`0x2BCA6` two tiles, flags `0x2BCAC` = 0x80, penY `0x2BCE8` = +0): pilot names
are renderB text, shared by every roster and panel.  Gate `nameplate_render_path`
pins the JP values on both images; a 12×12 flag there would draw every renderB
name token as an unrelated atlas glyph.

**Story dialogue plate, Chinese editions (2026-12-17).**  The plate above the story
dialogue draws the name in the 12×12 dialogue font on a plate 14 cells wide
(`data/patches/qol/nameplate.c`, in the QOL cave): `Plate_CommitName` replaces
`MsgWin_DrawText`'s `TextWork_CommitMain(&name)` call (0x2BDCC) and draws every
renderB cell of the parsed name as the atlas cell the table at `L.PLATE_MAP_RAM`
(pool A, `utils/speaker_plate.py`) gives it: the character's registered cell, as
dialogue prose draws it, so every pilot-name character is a renderA character
(`relayout_renderA.usage` counts the names as a mode1 use).  `Plate_DrawFrame`
replaces the seven frame copies (`Talk_Open`, window styles 6 / 3 / 2 / 1,
`BtlTalk_Open`, `BtlMsgWin_Open`), moves the frame's right edge 4 cells out and
widens WIN1 to x=133.  Battle quotes (`BtlLine_ShowTalk` → `Talk_Open`) use the same
plate (2026-12-22; until then a hook at 0x6573A kept their 8px names).  The name sprite is
14 cells, so the body text starts at OBJ tile +0x1C and the cursor at
916.  A 10-character name (卡嘉莉·尤拉·阿斯哈) draws its two dots 8px wide; any
other name is at most 9 characters of 12px.  The English build writes the JP bytes
back at every code patch marked `"edition": "zh"` (`build/en/build_rom.py
restore_jp_plate`).  Gate `dialogue_nameplate_geometry`.

The player can have the JP plate back (2026-12-24): the 設定 screen of the Chinese
editions has a row 对话姓名 大 / 小 (`data/patches/qol/settings.c`), kept in the
system save record's byte 0x0227E2D5 (1 = small, anything else = large).  Small sends
the 8px name the window drew and leaves the 10-cell frame alone; the dialogue log keeps
12px names.  English does not have the row.  Every edition has the row 游戏速度 1倍 / 2倍
(2027-01-02, byte 0x0227E2D7, 1 = double; `Fast_WaitVBlank` in `fastforward.c`).
settings.c draws all rows from one table, linked over the three original functions
0x020509C8..0x02051370; the labels and buttons of both rows, and the rows that move for
them, are the `chinese_layout` blocks of `3e3.json` / `3e4.json`.  Gate
`settings_graphics` holds the table's lines to the labels'.  English has its own eight
rows in the same table: `build/en/build_rom.py` writes the `"en_hex"` bytes of
code_patches.json (the word `Set_English`, the row counts), the labels are `layout` and
`add` of `data/en/image_text.json`, check `en_settings`.

### Two independent code tables (2026-12-09)

Each font path has its own table and no text borrows the other's:

* **renderA table** (`charmap.json` `two_byte_zh` + `one_byte`; the 12×12 atlas):
  every mode1 reader — dialogue, briefings, event text, barks, cut-ins, bios, ID
  effect details, the chapter card, `DICT_TEXT` string edits, and the mode1 labels
  (`retired_atlas_labels`, `atlas_tail_labels` 0–15, `post_dict_labels` 7–23).
* **renderB table** (`data/renderb_charset.json` + the 8×12 name face of
  `data/font/idname_glyphs.json`): every mode0 reader — the rows of the table above
  marked renderB only, the four description banks and the hangar parts included:
  their sources are renderB text (`encode_bank`), no longer ZH-band tokens compiled
  at build time (2026-12-10).

The accounting follows the same split (`utils/capacity.py`): a source or a pointer
string counts on one table once its reader is proven (`MODE1_ONLY`, `MODE0_ONLY`, the
mode0 families of `renderb_names._family`, a stage-title record's own `surface`), a
macro expands through its path's dictionary only, a stage script is scanned inside its
text blocks only, and `jp_hex` / `old_hex` reference bytes are not text.  What still
counts on both: the label pools' non-name entries and JP strings reached through a
field no reader of which is proven.

Gate `surface_table_isolation` walks every mode0 table field of the built image (and
the gallery banks and name lists) and fails if one draws an atlas cell; it also pins
the support cave's 攻 / 全 atlas literals to the renderA table.  Left on the bank
table, pending a reader proof: 射击 (`resident_caves` #765), 指挥 (`ui_names_bank`
#11) and 不按手册来 (`resident_caves` #798).

## 4. Block/segment grammar (stage dialogue)

A stage-file dialogue block is:

```
15 [seg1] 00 [seg2] 00 ... [segN] 00 00
```

* `0x15` = show-dialogue opcode; segments are 0x00-separated; `00 00` terminates.
* Segment prefix bytes from `{0x01, 0x15}` are control (blank cells / continuation); the
  rest is text. A standalone `0x00` renders the ▼ wait-for-input page break.
* Box geometry: **18 glyph cells × 2 lines** (12 px glyphs). Reflow fills line 1 then wraps;
  never end a line on an opening bracket (`0x0C 『` at page start is parsed as a *choice*
  marker — a reflow that orphaned 『 dropped the whole second line).
* **Padding rules**: pad a shortened NON-final segment with `0x09` ('…', keeps the separator
  structure intact); only final segments pad with `0x00`. Zero-padding a non-final segment
  creates a premature `00 00` terminator and collapses the block's segment count.
* Choice blocks (`0x0C..0x0D` wrapped, ≥2 option segments — 8 in the game) and blocks that
  interleave with combat scripts must not be rewritten structurally (see `STAGE_FORMAT.md`).
* Tutorial section headers are leading-`0x01` blocks; the stage builder grows them (keep the
  leading `0x01` run, which centers the banner). Translated since 2026-12-03.

## 5. Surface-specific grammars

### Barks (battle voice) — files `0/1/1dd/1de/c4f.bin`
A "voice set" chains sub-lines:

```
[SL1 text][00 03 00 0X][00 pad ...][05 VV WW 00 06 SS TT][SL2 text] ... [00 03 00 01]
```

Each sub-line is introduced by a `05 .. 00 06 ..` sub-header; the gap between a sub-line's
terminator and the next sub-header is **all-0x00 in the original**. The live renderer does
not skip stray bytes there: a single non-zero gap byte makes it fold the next header's
`0x05` into a bogus 2-byte token and the following sub-line renders as JP-atlas garble.
An edit that fits its JP run is written in place; a longer one grows its record, and the build
repacks the file through its arm9 offset table (`utils/data_files.bark_layout`; record < 256 B,
the readers' buffers in `utils/extract/layout.BARK_*`). Decode/verify per sub-line (header → its
`00 03 00 0X`); gates `battle_voice_structure` / `bark_framing` / `bark_lines` pair JP and ZH
records through each ROM's own table.

Inside a sub-line `BtlLine_Next` reads `00 03` as a row break and `00 04` as **insert the
current weapon's name** (31e.bin via `g_BtlWeaponNameIdx`; the names are the battle weapon-name translations, `data/zh/files/library/weapon_names.json`, format `weapon_list`): `[W]！/やっちゃえ！！` is
`00 04 06 00 03 …`. A translation must keep every JP `00 04` (161 lines once lost it and
showed a bare 「！上啊！！」; gate `bark_lines`) and the row breaks that keep each row
within 18 codes. In the zh text the insert is `{00}·` and the break `{00}。`.

### Cut-ins (combat famous-line banners) — file `1dc.bin`
Record grammar: `00 05 <face u16le> [row1] 00 03 [row2] (00 02 [next page] …) 00 03 00 01`,
walked by `IDCmdTalk` (rules_B.c ~L490 / ~L600) exactly like a bark: a `00` takes the next
byte as an op — `01` end, `02` next page, `03` row break, `05 lo hi` face override; any
other byte is a glyph (two bytes from `0xE0`).
* The leading `00 05 <face>` selects the portrait drawn with the banner; without it the
  pilot's default face (`Chara_GetFaceId`) is used. Records 27–29, 96–100, 447–449,
  534–536, 546–560 carry the special faces 301–314 (`0x012D..0x013A`). The high byte
  `0x01` of those ids is **not** a "no quote" sentinel (an earlier note here said so, and
  27 records lost their face as a result; fixed 2026-12-07, gate `cutin_lines`).
* Each page goes through `BtlTalk_ShowMessage` → `MsgWin_DrawText`: at most 2 rows of at
  most 18 codes (gate `cutin_lines`), and the page buffer is `0x40` bytes.
* Records are addressed via the arm9 offset table (943 × u32 @ `0x16EEA8`); growing the file
  requires rewriting that table + the sentinel @ `0x16FD60` + the byte-size ref @ `0x16C444`
  (derived at build time, gate `cutin_offset_table`). `IDCmdTalk_LoadText` copies one record
  by its table span and expands nothing at load time, so record growth needs no other
  accounting.
* The cut-in banner box is the standard 2-line dialogue geometry.

### ID-command names (8×12 renderB face) — `utils/idcmd_names.py`

The same registry (`data/font/idname_glyphs.json`) also carries the pilot, unit
and weapon names, the ID-command summaries and the pilot-skill names
(`utils/renderb_names.py`, §3): the JP original draws all of them in renderB, so
the translation does too, and one glyph per character serves every source.
`build/generate_idname_glyphs.py` collects the characters of all sources (the
description banks and the hangar parts included); a character whose renderB
identity is already itself reuses that slot, the rest are laid out in code-point
order over the free slots in ascending order — slots no other mode0 text draws,
counting the JP bytes the mode0 files keep (`utils/capacity.jp_kept`, read from the JP
ROM).  The allocation is one run from slot 224 (interrupted only by reuse slots and
cells other text draws) and the free cells, the headroom, one run above it (gate
`idcmd_name_glyphs` (4b)).  `build/encode_renderb_names.py` then rewrites the payloads.

The JP game draws every ID-command name (the 名台词 title) through the trampoline
with renderB: 8px advance, kanji ink in a 7×12 box (columns 1..7, rows 2..13, shadow
one row straight below).  The MuzaiPixel hanzi are 11 rows tall and sit on rows 3..13,
the rows of the renderB digits; the JP Latin capitals and the symbols set with them
(12 rows, 2..13) are refit to rows 3..13 (`refit` map of the registry, cells derived
from the JP ROM), so a line's hanzi, letters and digits share one height.  Every surface truncates **at runtime by glyph-code count**,
so the full line is stored and each screen shows its own prefix:

| surface | call site | codes shown |
|---|---|---|
| map ID-command menu | `IDCmdMenu_DrawText` 0x0202296E | 15 |
| 配属 | 0x02056A24 / ～ condition 0x02056A36 | 9; longer → 8 + ～ tile at col 0xB |
| map unit detail (lower) | 0x0203FC16 / 0x0203FBCA | 9; longer → ～ |
| map unit list | 0x02037838 / 0x02037846 / 0x02037874 | ≤9 whole, else 8 + ～ |
| BackStage ID row | 0x020488D8 / 0x020488EA | 9 |
| map unit detail (upper) | 0x0203396E / 0x02033972 / 0x02033992 | 14; longer → ～ |
| pilot page | 0x0205433E / 0x02054350 | 9 |
| pre-battle current ID | 0x0207F170 → 0x0207F184 (`stride8=8`) | 8 |

The translation keeps that design:

* **Source** — `data/zh/characters.json` `ids[].name.zh` is the name itself (no
  placement, no `ptr`).  The build encodes it on surface `idname`, deduplicates, and
  writes the bank into the retired JP atlas at RAM `0x0211D600` (after the system-text
  bank, before the briefing bank; ledger pool `retired_atlas_idcmd_names`, exact size),
  re-aiming each IDCmdTable name word with its JP value asserted.  A name may use at
  most max(15, its JP code count) codes.
* **Glyphs** — `data/font/idname_glyphs.json` maps each Chinese character a name uses
  to ONE renderB slot and its 32-byte cell.  A slot whose renderB identity is already
  that character is reused (`reuse: true`); every other character takes a slot whose
  renderB cell no other mode0 text draws (`utils/capacity.py`: token scan of the
  `data/zh` payloads by draw path, every `data/jp` pointer-site string and every
  `data/zh` ptr string, macros expanded).  A source only mode1 readers draw (stage and
  EV dialogue, briefings, ID details, cut-ins, barks, bios, 44a) reads the 12×12 atlas
  cell of the same slot number, never the renderB cell, so it does not hold a renderB
  slot; neither do `jp_hex` reference
  bytes.  Cells are the MuzaiPixel
  8×12 bitmap font (SIL OFL 1.1, `data/font/OFL-MuzaiPixel.txt`) rendered at 12px into
  the renderB grammar.  Regenerate with
  `build/generate_idname_glyphs.py --font MZPXorig.ttf --rom <built ROM> --jp <JP ROM>` after a name
  edit adds a character (it keeps existing slots).
* **Variants** — `utils/idcmd_names.VARIANTS` maps a simplified character to the JP
  form whose renderB slot it takes over (`应` ← `応`, slot 405): the cell is redrawn as
  the simplified character and recorded `reuse: true, variant_of: 応`, so every mode0
  string that draws the slot — including the read-only `DICT_SYS` macros the
  battle-effect banks call (反応 → 反应) — shows the Chinese form.  A variant is
  registered whether or not a zh string spells it; gate `idcmd_name_glyphs` accepts
  exactly these declared identity changes.
* **Encoding** — registered characters encode as their slot; punctuation, digits and
  Latin letters as the renderB-native glyph; `·` draws with renderB `・` and `—` with
  renderB `ー` (the JP lines use ーー).  No ZH-band atlas token appears in a name, so
  N codes are exactly N×8 px and the runtime limits keep every field in its box.
* **Length helper** — `Pilot_GetIDCmdNameLen` (0x02054DB4) counted BYTES, so a name of
  5+ two-byte codes got a spurious ～; the code patch at file 0x54DBC makes it count
  codes (`data/patches/code_patches.json`).
* **Decode** — on a translated ROM the registry overrides the renderB identity of its
  slots (`utils/extract/identities.py` `renderb_zh`); the JP ROM keeps the JP identities.
* Gates: `idcmd_name_glyphs` (cells present, identity reuse truthful, no other text on
  an allocated slot, every name byte-exact), `field_width_budgets` (no 12px code in a
  title, length ≤ max(15, JP)), `id_command_names` (garbage / coverage ratchet).
* **Extension tier** — renderB-path slots run to 2195: slots 2093..2195 (beyond the JP
  table, which ends where `DICT_SYS` begins) draw from 103 cells in hole A of the retired
  atlas (`ROM_STRUCTURE.md`, renderB extension tier); the generator hands them out last.
* **Headroom** — `python -m utils.capacity <built ROM> --jp <JP ROM>` counts the free
  renderB cells (mode0), the free ZH-band and JP-band atlas cells (mode1) and the byte
  tail of each text pool; gate `capacity_headroom` holds them at or above
  `capacity.HEADROOM` / `POOL_HEADROOM`, which only go up.

### Names & labels (arm9 pools)
Strings are NUL-terminated, pointer-referenced from tables (char-DB, master table,
ID-command table, offset tables — see the address map). In-place edits must fit the original
byte budget (NUL-pad the tail); longer text is relocated to a proven-safe pool and the
pointer/offset repointed. Mind three things: the reader's accepted pointer ranges
(LESSONS C5), sequential NUL-walked stores that cannot be re-framed (LESSONS C4), and
alignment where tables are involved.

## 6. Width budgets (the "too-wide ZH freezes/blanks" rule)

Overflow is about rendered **pixel width**, not byte count. ZH hanzi advance 12 px where JP
UI text advanced 8 px, so same-byte-length text can be 50% wider. The enforced invariant on
every re-encoded string: **rendered ZH width ≤ rendered JP width it replaces** (the JP fit
its field; staying ≤ it cannot overflow). Width counting expands dictionary macros
recursively (JP lines are macro-compressed; counting a macro as one cell undercounts JP and
false-flags the ZH).

**Fields counted in codes.** `Text_Printf` (0x02013BE0) `S<n>` right-aligns: a label of fewer codes
than n gets blanks in front (8 px mode0, 12 px mode1), so a translation shorter than the Japanese
moves right and its end is cut off by the box (命中 in ヒット's `S3`, long-range result panel, fixed by the
0x59710 patch to `S2`). `S-<n>` and `Text_SetString(.., n)` pad behind the text and drop the codes
past n. Gate `label_code_counts` holds every label and name in such a field, in all editions; its
fixed-label table is `test/golden/label_code_limits.json`.

Measured field budgets (px unless noted):

| surface | budget |
|---|---|
| dialogue / bark / cut-in box | **18 codes × 2 rows** — `MsgWin_DrawText` clamps each row (`n > 18 → 18`) after macro expansion through `0x0212D770`; every code counts 1 (a Latin letter too: PLANT = 5). A bark `00 04` row also holds the weapon name (≤ 14 codes in ZH), so its other codes stay ≤ max(4, JP). Gates `dialogue_row_codes`, `bark_lines`, `cutin_lines` |
| ID-command LIST summary | **64 px** (column x176, clipped by the selection bracket at x240) — 8 renderB codes (8 px each); summaries are written out in full within that (2026-12-07: 手下留情, 全队命中↑, 指挥范围战斗力↑ …, no 1-hanzi abbreviations), in pool A |
| ID-command detail box | ~76 px (≈6 hanzi + margin) |
| ID-command titles, all surfaces | **code count, 8 px each** — the game truncates every ID-title surface by glyph codes (15 / 14 / 9 / 8, table in §5 ID-command names), so a title fits when every code is an 8px renderB glyph; the binding box is the pre-battle current-ID row (`stride8=8`, 8 codes = 64 px). On 配属 the three 2-tile-high rows share a worst-case 72-char-tile reservation `0x263..0x2AA` (max 12 tiles/row including the engine's padding/advance), and the right ability bank begins at the non-overlap boundary `0x2AB` (LESSONS §A15). Gate: `field_width_budgets`. |
| chapter title (`stage descriptor +0x10`, shared by load list and battle terrain page) | **10 fullwidth glyphs shared cap.** The load list draws at x=48 before the status frame at x=200: 12 glyphs (144 px) fit and a 13th is overpainted; its decoder cap is 26. The battle terrain page draws at x=96 before `回` at x=216 and passes a hard decoder cap of 10: a 10-glyph probe reaches x=216 exactly, while the 11th is not drawn. Normal-flow py-desmume probes used cartridge saves on both surfaces; `stage_titles.json.display_limits` pins the measured geometry. |
| speaker nameplate | **112 px** in the Chinese editions' story dialogue and battle quotes (14×2-tile surface, 12px cells: 9 characters, or 10 with two 8px dots; §3); the English edition keeps the JP 80 px (10 renderB codes). The sprite width is created in `MsgWin_Open` and `BtlMsgWin_Open`, both 14 (a create/render mismatch tears the plate, LESSONS §A13). Gate: `dialogue_nameplate_geometry`. |
| **pilot / unit / weapon names, all surfaces** | **code count, 8 px each** (renderB, §3): every reader truncates by codes (pilot 10, unit 13, weapon 12, JP limits), so a name fits when its code count fits; no pixel cap remains. The older 12 px budgets (pilot ≤84 px, BackStage weapon 104 px) still pass and are now slack; the pre-battle weapon row (96 px) is measured per glyph. Gates: `glyph_width`, `weapon_name_width`. |
| 编成 detail-plate name window | **80 px, JP** (10 tiles): the name row is OBJ text (widget tile 0x83, x=64 y=8). Its width lives in two immediates that MUST stay equal, widget create @0x54BE0 and redraw render @0x5487E (LESSONS §A13). The 88 px widen (11 tiles) existed only for 12 px names and was retired 2026-12-06; 8 px renderB names are at most 9 codes = 72 px. Gate: `dialogue_nameplate_geometry`. |
| BackStage weapon-name field | 104 px (was 80 px; widened by a 1-byte field patch, scoped to names ≥14 cells natural width) |
| Pre-battle current-weapon name | **96 px = 12 renderB name codes** (8 px each; a ZH-band atlas cell would take 12). The `0x0207EEFE → 0x02012F58` path renders through the trampoline rasterizer into DTCM context `0x027C3308` (`stride8=12`, `height=2`, destination `0x0620E800`). Every real unit weapon name must stay ≤96 px measured per glyph (2026-12-10: the gate had still counted 12 px per code, which wrongly kept 帕尔杜斯3连装诱导弹 = 80 px and 双联超高初速防盾炮 = 72 px short); the row-stride clip is a crash guard, not permission to ship a visibly truncated ninth glyph. Gate: `weapon_name_width`; engine guard: `glyph_row_clip`. |
| Pre-battle current-ID name | **64 px (`stride8=8`)** = 8 renderB codes. The same battle-confirmation builder calls the ID accessor at `0x0207F170` and the renderer at `0x0207F184` (`Text_SetStringA`, limit 8), sharing raster destination `0x0620E800` with the current-weapon field. An injected 108px source visibly corrupted the lower glyph strip, while the scoped row clip contained it without a freeze; with all-renderB titles the 8-code limit keeps the row at 64 px. Gates: `field_width_budgets` (all ID records) and `glyph_row_clip` (the 8-tile call path plus shared runtime guard). |
| unit-list carried-name field | 6 glyphs (longer names clamp; trailing cells blanked) |
| special ability/defense box (1df/1e0) | lines pre-broken by `00 03` stops (2 lines/record in 1df, 3 in 1e0 — trailing stops are the drawer's empty lines, NEVER pad them away, see LESSONS D8); ≤26 glyphs / 208 px per line (drawer buffer + JP max) |
| library bio box (324/c4b) | **18 cells/line** (17 on `{00}·{01}` indented quote continuations) × **6 lines/page**; explicit break grammar (`00 04` continuation, `00 04 01` indent, `00 07` page, `00 01` end); every line of one bio filled to one common width (the narrowest that keeps the 18-cell line counts; bios may differ — owner 2026-12-10), no no-start punct at a line head, no line ending on an opener, Latin/digit runs kept whole where any width allows (`build/reflow_bios.py`). **Byte cap per record: 432 B unit / 580 B character** — `Omake_LoadUnitBio/LoadCharBio` copy the record to `0x0641C000` (OBJ VRAM bank B) + `0x3E50` / `+0x3DBC`, and the bus past `0x06420000` is unmapped, so a longer record loses its tail and terminator (JP maxima 428 / 576; gate `bio_load_buffer`, `reflow_bios.py check`). Author bios as plain quote + pages and lay them out with `build/reflow_bios.py` (greedy line count, breaks chosen at sentence ends / 、 by DP; `check` also rejects unencodable glyphs and forbidden punctuation). Gate: `bio_line_geometry` |
| parts/caption viewer | fixed 5-line window; ≥3 trailing blank lines needed or the next record bleeds in |
| barks | byte-length-locked in place + sub-line framing (§5) |

## 7. Encoding conventions for the Chinese text

These are hard constraints from the glyph inventory plus owner style decisions (see
`TRANSLATION_GUIDE.md` for the full style guide):

* Pause = `、` — the font has **no `，`**. New text must never contain `，`.
* No tilde (`～`/`〜` absent); compensate with `……`.
* Ellipsis = `……` in pairs (single `…` only as structural pad, §4).
* Full-width `！？`; interpunct `·` (U+00B7); Japanese `・` is normalized to `·`.
* `▼` (encoded as the standalone `0x00` page break) is the wait-for-input marker.
* All CJK all-atlas (≥2196); shared narrow hanzi (0x86..0xDB) acceptable only where the JP
  surface already used them (they are correct ZH, 8 px).
* Exception: ID-command names are all-renderB (8×12 name glyphs, §5 ID-command names);
  there `——` is drawn with renderB `ーー` and `·` with `・`.
* No spaces in the all-atlas scheme (no space glyph); a `0x01` blank cell is the visible-gap
  device where needed.
* Line breaks: fill-then-wrap at 18 cells; don't orphan opening brackets.
