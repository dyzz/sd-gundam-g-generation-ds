# EN — the English edition

`data/en/` is the English text. `build/en/build_rom.py` lays it over the Simplified ROM: the
stage dialogue and the pilot names are English, the rest of the game stays Simplified for now.
The normal build (`build/build.py`) does not read it.

The method was tried on STG00 first (`sdgundam/analysis/en_trial_20261212`, two spacing
variants). The owner chose variant A on 2026-12-12: MuzaiPixel's own advance, the shadow column
is the gap between letters, a space is 3 px.

## Corpus

```
data/en/stages/_STGxx.json   one file per data/zh/stages file: its dialogue edits
data/en/characters.json      one entry per char-DB record (cid)
```

```json
{"language": "en", "source": "data/zh/stages/_STG00.json",
 "entries": [{"key": "edits[jp_offset=0x111e]", "jp_sha256": "…", "status": "draft",
              "origin": "recomp:work", "text": "...Well?"}]}
```

* `key` names the Simplified record. The text is translated from the Japanese, so
  `jp_sha256` hashes the Japanese block bytes (the Japanese name for `characters.json`).
* `status`:
  * `todo`: no English yet, so the line keeps its Simplified bytes;
  * `draft`: imported, not touched;
  * `edited`: changed by hand;
  * `reviewed`.

  Set `edited` when you change a text, so the next import leaves it alone.
* `origin` says where a draft came from:
  * `recomp:content`: the translation master, sdgundam-recomp `content/locales/en`
    (docs/TEXT_MASTER.md), the only source since 2026-12-17;
  * `recomp:work`, `same-jp`, `recomp:cid` / `recomp:ja`: imports before that date, from the
    recomp's worksheets. A draft that still equals the master keeps its old `origin`;
  * `claude`: written for this patch where the recomp has no line (status `edited`).
* `text_at` marks a **mixed block**. 55 Simplified records start at a 0x15 that is really an
  operand byte (`06 15 02`), so live script commands follow, including pointer operands
  `13 <u32 into the stage buffer> xx`. The real line is the 0x15 after the last of them and runs
  to the block end. The build keeps the bytes before `text_at` verbatim and replaces only the line;
  `utils/stage_text.apply_edits` relocates the kept pointers. The import finds `text_at` from the
  JP bytes (`utils/stage_lines.text_at`), and the recomp keys these lines there (all 52 it has
  agree). `no_line` marks the two command-only blocks (STG03_2 0xa6d0, STGFB1 0x2311): they stay
  `todo` and keep their bytes. Replacing a whole mixed block would drop its commands without an
  error, so a new mixed block must get `text_at` before it gets text.
* **Script edits with a line.** The Simplified files 520 more mixed blocks as `"kind": "script"`
  (its byte-relocation records), and their lines are Simplified too: the build used to apply
  them as they are, so these lines read in Chinese. A pointer may start up to four bytes before
  such a block (`13 [81 | 15 33 02]`, its first bytes a separate 1-byte edit). The import gives
  each one whose bytes before the line are the JP bytes an entry with `text_at`
  (`utils/stage_lines.script_line`); all 520 are in the recomp. `zh_line: [start, end]` marks the 3
  STG98 script edits whose Simplified rewrote JP subroutine calls into a gasp of its own
  (`00 00 15 啊、啊…… 00 00`): the build keeps the Simplified bytes around the span and puts the
  English line in it. Gate `en_stage_left` fails on any dialogue / script edit that still
  carries a Simplified line and is not a `todo` entry.
* The recomp tables are read with `csv.QUOTE_NONE`: a field may start with `"` (the 『』 inner
  voices), and the default dialect took such a field as quoted and dropped its quotes (806
  lines, fixed 2026-12-13). Weapon names whose JP has no brackets drop the recomp's quotes.
* Line breaks (`\n`) only mirror the Japanese and are ignored, because the build refills every
  line. `{01}` (the Japanese full-width blank) reads as a space.
* A name entry may carry `"short"`: the form the 80 px speaker plate shows (the English build
  puts back the JP plate the Chinese editions widen, `restore_jp_plate`). Without it, the
  build shortens a name that does not fit, rule by rule (`utils/en_text.PLATE_RULES`):
  Federation→Fed., Senior→Sr., (ZERO System)→(ZERO), and so on. Shortening stops at the
  first form that fits. `work/en/summary.json` lists every shortened name.

| Command | What it does |
|---|---|
| `python build/en/import_recomp.py --jp JP.nds [--recomp DIR]` | drafts `todo`/`draft` entries from the master |
| `python build/en/import_recomp.py --jp JP.nds --check` | writes nothing; exits 1 if a hand-edited entry is stale or orphaned, or an event line, bark, condition or bio differs from the master |

Since 2026-12-17 event lines, barks, conditions and bios come from the master too. An `edited` entry
is an override: it stays because the master's wording does not fit (the narration of STG00, STG06SP,
STG08A / B and STG98, 33 event lines, conditions 59 and 79) or because the master has no such
line. When the master words it the same way, the import makes it a `draft` again.

Import of 2026-12-12: 26,339 dialogue lines, 350 of them `todo`. On 2026-12-13, 52 of them
turned out to be mixed blocks the recomp has (now drafted through `text_at`), and 293 were
written by hand (`claude`): lines the recomp lacks, the STG98 epilogues and test-stage labels,
and the developer placeholders (`（適当なセリフ）` → "(Placeholder line)"). The last five
(the two `no_line` ellipsis blocks and three broken developer strings: STGX6A_2 0x1025 /
0x240c, STGXXB 0x2c03, JP bytes that are not real text) were written by hand on 2026-12-13
from the Simplified ("...", "Ah, ah!", "My mission..."): no `todo` is left. All 562 names are drafted. Also on 2026-12-13: the 520 script-edit lines above
(drafted from the recomp) and the 3 STG98 gasps (`claude`).

## Glyphs

`utils/en_text.py` holds the shared part.

* **Face.** MuzaiPixel 12 px (`MZPXorig.ttf`, OFL; passed with `--muzai`). A letter's
  advance is the font's own advance. A glyph that inks left of the pen, like the comma's
  tail, is moved right, and the extra column is added to its advance.
* **Cells.** A cell holds 1–3 letters (a space counts) whose ink is at most 12 px. It is
  drawn with the JP grammar (`font_atlas.shadowed_cell`): stroke 1, shadow 2 to the right,
  below and below-right.
* **Splitting.** `cells_of` splits a row into the fewest cells.
* **Byte cost.** `cells_of` picks the cheapest split: fewest bytes first, then fewest
  codes.
* **One-byte cells.** One-byte codes `0x16..0xDF` that no atlas-path text left in the ROM
  draws take the most used cells, so those cost 1 byte instead of 2. These codes are mostly
  kana cells. `free_one_byte` scans:
  * every data/zh source except the dialogue blocks English replaces;
  * every pointer string;
  * the font1 code table (digits and signs of runtime-built text);
  * with macros expanded.

  Of 202 codes, 130 are free. The choice is iterated three times, because the split moves
  toward the cheap cells.
* **Two-byte cells.** The other cells take ZH-band slots that are `zh_empty` in the
  Simplified ROM (`capacity.glyph_report`), skipping tokens whose low byte is 0x00 or 0x15.
  That leaves 858 slots.
* **When the cells do not fit the slots.** The text would use about 3,800 different cells.
  The build then keeps only the most used multi-letter cells; every single letter stays
  available.
* **Names.** Names are drawn on font0, where a one-byte code is a renderB glyph, so they use
  two-byte cells only.

**What this buys.** One-byte cells cut the dialogue's bytes by about 27%. An unlimited
two-byte cell set would cut about 5% more. The page count does not change.

## Advance

`Text_DrawCodes` (0x02013220) is the only place the pen moves.

* **Loop hooks.** Its two loop increments each BL to a cave:
  * font1: 0x13242, `penX += 12`;
  * font0: 0x13266, `penX += 8`.
* **What a cave does.** It reads `codes[i]`.
  * font1: a code below 0xE0 adds `tab1[code]` (224 bytes). A slot inside
    `[EN_LO, EN_LO + EN_N)` adds `tab2[slot − EN_LO]`.
  * font0: only the ZH-band range applies, and it adds `tab2[…] − 4`, because the font0
    trampoline already adds 4 for ZH-band slots.

  Every other code keeps 12 or 8, so all other text is set exactly as before. Codes and
  slots in the tables that are not English hold 12.
* **Where the caves live.** The caves sit at `0x0212BC10` (font1, 40 B) and `0x0212BC38`
  (font0, 32 B). The literals `EN_LO, EN_N, &tab2, &tab1` sit at `0x0212BC58`, followed by
  `tab1` and `tab2`. This is the free tail of the `retired_atlas_tail_labels` pool: old JP
  atlas pixels, with no reader.

Other code patches, with the old bytes asserted:
* **Commit columns.** `Text_CommitToSubBg`, `Text_CommitToMainBg` and `TextWork_CommitMain32`
  (the buffered text: part captions, the 相性 list, map unit info) map
  `cols = (penX + 7) >> 3` (the value left by the Simplified clamp caves at 0x12C4A, 0x134AE
  and 0x1359A).
  English cells advance less than 8 px a code, so a line could map fewer columns than JP did,
  and the map cells after it kept other strings' tiles. That caused the stray strokes beside
  the formation screen's truncated ID lines and after "Lv 18", the right of a short part
  caption, and after "Johnny Ridden" in the 相性 list (9 codes, 69 px: 9 columns; the 10th kept
  the last pilot's entry, which now pointed at the bottom of his own "Jo"). The Simplified
  clamps there cap these lines at 10 / 13 columns, above their code counts. BLs at 0x12C50,
  0x134B4 and 0x135A0 go to
  a 16-byte cave right after `tab2`. It raises `cols` to `tw->count` (what JP mapped for the
  same codes), then does the two instructions it replaced. The stored "Lv" label pads with
  {01} (renderB blank) to its JP 8 codes.
* **Formats counted in codes.** `Text_Printf` puts a blank before a string of fewer codes than
  its `S<n>`. The long-range confirm screen prints "Tg" (one code) as `S1`, not `S2`, and the
  chapter card uses `S5 S-4`, not `S5S4`, so the number starts at one place after "Session"
  (`build_rom.FORMATS`; gate `label_code_counts`).
* **Defence order.** `BtlS_DrawFormationLine` (0x0207ED3C) shows 散開 / 維持 under each
  defending unit of a long-range battle in 2 tiles. `movs r0, #2` at 0x7ED6A is both `tw->w`
  and the code count. 8 gives 64 px for "Spread" / "Hold": the row is empty to the right,
  and the buffer is cleared for 0x300 bytes, which is 12 tiles × 2 rows.
* **Row clip.** `Text_BlitGlyphRow` draws a cell in chunks of 4 px. The Simplified clip (cave
  0x11C448, on the maps it admits, the story scenes' 0x0601E000 among them) dropped a chunk whole
  when its last pixel passed the row's right edge. 12 px cells end on the edge; English cells end
  anywhere, so a row of 214–216 px could lose the right columns of its last letter ("their way to
  take" lost part of the e, 2026-12-22; 397 dialogue rows, 36 battle quotes, 29 event rows, 18
  cut-ins and 2 narration rows had such an ending). The clip's tail at 0x11C52C now jumps to a
  32-byte cave after the turn counter's, which shortens the chunk to the pixels inside the row.
  Only the English ROM has this; the Chinese ROMs keep the Simplified clip.
* `MsgWin_DrawText` row clamp 18 → 32 codes at 0x2BD76, 0x2BD7A, 0x2BDA2 and 0x2BDA6.
  `TextWork.codes[0x21]` holds 33. `Text_BlitGlyphRow` does not clip, so the build checks
  every row's width.
* `Talk_Open`'s "show the whole page" count 0x24 → 0x40 at 0x2BB96, 0x2BBD0 and 0x2BBFA.
  The battle paths (`bsc_C.c`, `rules_B.c`) still use 0x24.

## Dialogue layout

`paginate` fills each block anew.

**Rows and pages:**
* A row is at most 216 px (the 27-tile box) and at most 32 codes. A last letter whose shadow falls
  outside its advance (the em dash, f) needs that column too (`Face.tail`).
* A page has two rows.
* A row may break at a space or after an em dash.

**Choosing the breaks:**
* The fewest pages come first.
* Among layouts with the same page count, the costs below decide:
  * a page break after a sentence end costs 0, after `, ; : —` costs 10, anywhere else 30;
  * a page that is not the last pays for its unfilled space, up to 40;
  * a last page holding less than half a row pays up to 40;
  * a second row of less than a fifth of a row costs 20.
* Each page fills row 1, then row 2.

**Special blocks:**
* **Long blocks.** A block that needs more pages becomes several `15 l1 00 [l2 00] 00`
  blocks. The JP does the same in 129 places in STG00 alone.
* **Choices.** A block whose every segment is `0C … 0D` is a choice. Each option keeps its
  row and its brackets, and the option count must match the JP.
* **Banners.** A tutorial banner (JP `15 01 01 …`) is re-centred with 0x01 cells, by
  pixels.
* **No English.** Lines without English keep their Simplified bytes. Script edits are not
  touched.

Each stage file is rebuilt with `stage_text.build_stage_file`, which relocates pointers and
checks alignment, and must stay within 0x13400.

**When a stage does not fit.** The JP keeps a stage's dialogue small with dictionary macros,
and the rest of the file is large. Without macros, `_STG21A` (the largest stage, 66 KB that
is not dialogue) and `_STG98` (the most dialogue, the story-all-clear talk) overran the cap
by about 1.5 KB each. The English build now has macros of its own (next section). A stage
that still overruns keeps all of its dialogue in Simplified, and the build runs again without
it. `summary.json` lists such stages under `held_zh_stages`, with each one's overrun and its
longest blocks. As of 2026-12-12 no stage is held.

## Dictionary macros

`utils/en_dict.py`. Font1 expands a code ≥ 0xF000 into entry `code − 0xF000` of
`g_TextMacroTables[1]` (DICT_TEXT, 0x0212D770). The table holds 4,080 u16 offsets, then
0-terminated strings. `Text_PushCode` / `Text_ParseString` (inf_E.c:836–862) are its only
readers. The only path that pushes a code from code is `%C` in `Text_FormatAndDraw`
(bs_A.c:605), and no format string in the game uses it.

**Which entries are free.** An entry is live if text the English build keeps references it,
directly or through another live entry. The sources are every text the code reads with font1
or with an unproven font, following the code-derived inventory
(`text/inventory/code_text_sources.tsv` in the sdgundam repo):
* every `data/zh` source, including the dialogue that English replaces;
* the JP bytes the fork keeps, and every ARM9 pointer string;
* the ARM9 script library (0x02194000–0x021AE000) and string pool, scanned end to end as text;
* the text data files (barks, cut-ins, bios, names, EV titles), scanned end to end;
* every display block a linear or candidate scan finds in the JP stage bytes outside the
  fork's edits, including unreachable templates;
* any entry holding a byte an ARM9 word points at (entry 682).

Result: 789 entries live, 3,291 free, with 14,913 payload bytes in 555 runs. Gaps between
entries are kept, including the font1 code table at 0x02133EC4.

**Filling them.**
* Phrases are whole words, optionally with their trailing space. They are picked greedily over
  all English rows by bytes saved (`n × (cost − 2) − (cost + 1)`), in rounds of 64, and stop
  when no phrase saves 8 bytes.
* Phrases are packed best fit into the free runs. They take free entry numbers whose low byte
  is not 0x00 or 0x15.
* Every other free entry points at an empty string, and every free byte not used is zeroed.
* The row DP (`en_text.units_of`) may cover a phrase starting at a word start with one macro:
  2 bytes, which still count as the macro's own codes. A row whose codes would pass the
  limit is encoded without macros.
* Cells are limited to those that already have a code (`Face.only`), so a macro boundary
  never needs a new cell.

On 2026-12-12 this gave 1,761 macros (14,464 B) and 56,674 uses. `_STG21A` came to 77,689 B,
1,159 B under the cap.

## Unit and weapon names, ID cut-ins

**Names.** `data/en/names.json` holds one entry per distinct Japanese unit or weapon name
(232 and 228, from the recomp). Every font0 name pointer is re-aimed: pilot char-DB +4, unit
master table +0 and the weapon sub-records (562 + 675 + 2,078 sites).
* Each field is checked as the game's renderB surfaces see it. The box is opaque and the
  trampoline draws a 12 px cell from its pen, so the last cell's pen x + 12 must stay within
  the field: pilot 80 px / 10 codes, unit 104 / 13, weapon 96 / 12.
* `UNIT_RULES`, `WEAPON_RULES` and `PLATE_RULES` shorten a name until it fits. A `short` in
  an entry overrides them.
* A Simplified name string is reused when every pointer into it is a re-aimed site. Adjacent
  strings merge. Unit and pilot names stay below 0x02190000; weapon names may go above.
* Multi-letter cells are picked by use, a name's cells weighing 20 dialogue uses. A name
  that stops fitting keeps the cells it was fitted with.

**ID cut-ins.** `data/en/cutins.json` holds the 942 1dc.bin records (623 by record, 319 by
the same Japanese). Each is reflowed like dialogue and uses the macros.
* `IDCmd_PlayCutIn` copies a page into `msg[0x40]`, so a page plus its separators must stay
  within 64 B. A page that does not fit becomes one row a page.
* `IDCmdTalk_GetTextSize` returns a u8, so a record must stay within 255 B.
* The offset table (0x0216EEA8) and size word are derived from the rebuilt file.
* The dictionary liveness scan leaves out files the English rewrites (`ENGLISH_FILES`).

## ID-command names

`data/en/idnames.json` holds the English line of each of the 1,410 IDCmdTable records (640
distinct Japanese lines, from the recomp, by the Japanese text).

As in Japanese, the whole line is stored and each surface truncates it at runtime by code
count (decomp call sites):

| surface | codes | field |
|---|---|---|
| pre-battle current ID (`bfx_H`) | 8 | 64 px |
| 配属, map detail lower, BackStage, pilot page, unit list (`mui_C/H`, `bs_D/H`) | 9 | 72 px; a line of more than 9 codes gets a ～ tile 64 px after the start, over the 9th code (配属 draws 8 + ～) |
| map unit detail upper (`mui_A`) | 14 | over 14 codes, ～ at 104 px |
| map ID menu (`rest_B`) | 15 | 120 px |

`en_text.id_step_ok` holds those rules. The last cell's pen + 12 must stay within the field,
and the codes drawn under a ～ must end before the tile, so no half letter shows next to it.
`id_name_cells` picks the cells: at most 15 codes and the most characters on each surface. A
cut at a word gap counts 3 more. On the 8-code battle row, which cuts with no ～ tile, it counts
6 more ("Know your place!!" shows "Know your", not "Know your pla"). That moves the cut to a
word gap on 61 lines and costs the other surfaces a few letters.

**Names that fit whole keep their cells.** The cell restriction ("When the cells do not fit the
slots") counts use, so a small text change elsewhere could take a cell away and cut a name by a
letter ("This isn't a kids' game!" lost its "game!" that way). The build works out every name that
15 codes can show whole (`id_whole`) and forces the cells it needs, so an import no longer
changes which names are whole.

Last build (2026-12-17): 637 lines.
* Shown whole: 55 on the 8-code row, 79 on the 9-code rows, 294 on the 14-code row and 334 in
  the ID menu (50 / 65 / 261 / 296 before the rule). No name lost a whole form.
* The English names need about 17 KB. The Simplified bank is 10 KB.
* The rest goes into Japanese name strings the Simplified build no longer points at
  (`jp_name_regions`). It takes every ID, pilot, unit and weapon name of `data/jp` whose bytes
  are still the JP bytes and that no ARM9 word points into: 13.4 KB.

## ID summaries, map-menu details, 1db boxes

**Summaries** (IDCmdTable +8, 1,410 sites, `data/en/idsummaries.json`, 120 distinct). The ID
list column is 8 renderB codes / 64 px, so a summary is a short form, never cut:
`en_text.summary_name`.
* Fixed words: "All" for 全軍, "No ID" for ID 封印.
* `SUMMARY_RULES` shorten in order: Acc, Eva, Pow, Off, Def, ↑, &, +.
* `SUMMARY_SHORT` covers the rest, e.g. "Pierce" for 特殊防御無効, "Dodge" for 完全回避,
  "No X" for seals.

**Map-menu details** (`DETAIL_OFFTAB[didx]`, 246, `data/en/iddetails.json`). `IDCmdMenu_DrawRows`
draws three font1 lines at x=8 in a 27-tile window (208 px). `Text_SetString(n=0)` fills
`TextWork.codes[0x21]` unchecked, so a line keeps to 32 codes (macros expanded).
* `en_text.detail_rows` lays them out: the "Use / Target" head on line 1, the effect split
  evenly over lines 2–3, without "(Effect) " only when it must.
* Ten effects need `DETAIL_SHORT`.
* Records go to the original detail pools, 4.5 KB left.

**1db boxes** (status-screen ID page and BackStage ID page). Both readers (`mui_C`, `bs_D`)
index 1db by the same didx and draw five lines, each closed by `00 03`, each cut at 9 renderB
codes in 80 px columns.
* `data/en/command_effects.json` holds each didx's five Japanese lines (decoded from the JP
  ROM) and an English line for each of the 106 distinct ones. Each English line is within
  72 px / 9 codes. Lines of one Japanese sentence stay in order and read on in English.
* A didx the IDCmdTable never reaches gets an empty box. Identical boxes share bytes.
* The status screen loads the four effect banks back to back, so 1db must fill exactly its
  0x2404 slot. Records that do not fit go to a name region; both table copies hold
  (RAM - reader base) mod 2**32 for them.

## Skill, special-defence and terrain names; the other effect banks

**Names.** `data/en/ui_names.json` holds an English name (and a `short` form where needed)
for each JP pilot skill, special defence and terrain name. The build re-aims every pointer
site in the four tables (`UI_FAMILIES` in `build_rom.py`); each site takes the first form
that fits its readers:
* pilot skills (0xFC648, stride 0x20, 474 sites): 9 codes in 80 px columns
  (`mui_H` 0x0203E9EC, `bs_H`), so ≤ 72 px / 9 codes;
* special defences (0xE71B0, stride 0x1C, 227 sites): drawn with 0x14 codes from x 0x18
  (`mui_D` 0x02037CEC, `bs_H`), so ≤ 160 px / 20 codes;
* `g_SpDefNames` (0x1B60DC, 18 words): the battle scene finds a unit's special defence by
  `memcmp(name, g_SpDefNames[i], 4)` (`bsc_D`). Both tables point at the same English
  strings, and the first 4 encoded bytes of every name must be unique (build and gate);
* terrain (`g_TerrainTable` 0xE6D70, stride 0x10, 67 sites): `TextSprite_RenderSub(1, 0xC,
  ...)`, mode0, 12 tiles, so ≤ 96 px / 12 codes.

**Effect banks.** 1da (ID-ability cards), 1df (mecha special abilities) and 1e0
(special-defence descriptions) are written the same way as 1db (`BANKS` in `build_rom.py`).
* `data/en/effect_banks.json` maps each JP record (its lines joined by " / ") to English
  lines, and each record index to its JP key.
* Budgets: 1da 6 lines of 72 px / 9 codes; 1df 2 lines and 1e0 3 lines of 208 px / 26
  codes (`Text_DrawStringBuffered(..., 0x1A)` from x 0x18).
* Status-screen slots, which each file fills exactly: 1e0 0x440, 1df 0xD10, 1db 0x2404, 1da
  0xFCC. Records that do not fit go to a name region, as for 1db.
* Review: 自軍総ダメージ is read as damage taken (the SEED / ZZ triggers); 射撃攻撃力 is
  "Shot Atk" on the cards; 全弾発射 is "Full Burst".

## UI labels

`data/en/labels.json` holds every UI label the English re-aims: the JP string, its font mode,
its pointer sites, and for each site its reader's budget `[px, codes]`. The budgets were
traced in the decomp, one reader at a time. Each site takes the first English candidate that
fits its reader (`site_text` overrides a site), so one JP string may get a long form in a
wide field and a short one in a tight field (回避 is "Evade" as a weapon line, "Eva" as a
stat label).
* Cells are two-byte only, in either mode. A cell is counted as 12 px from its pen
  (`T.label_span`). `{01}` is the JP blank code: 12 px in font1 and 8 px in font0.
* `{PAD:n}` adds blanks and 3 px space cells up to pen x n. The cells before it must end by
  n. Three kinds of reader need this:
  * **Fixed-wrap text sprites.** The BackStage caption (`BstgMenu_DrawCaption`,
    `TextSprite_RenderMain(2, 0x24, ...)`) is one 432 px line that the sprite shows as two
    216 px rows, so line 2 starts at `{PAD:216}`. The sortie question (`BstgSortie_InitScreen`)
    does the same at 168 px.
  * **Digit overlays.** The "learn at level" label gets its level drawn from x + 24, so
    the label is "Lv{PAD:24}". "At Lv" ran into the digits in the emulator.
  * **The 200-units caption.** A "200" sprite covers 72 to 108 px of line 1.
  * **Hangar STATUS stamps** (`BstgHangar_DrawFixedLabels`, table 0x021B5138, 24 px stamps
    copied next to 8 px digits). 装甲 and the terrain class follow a value with no gap, so
    their hangar sites are "{PAD:4}Arm", "{PAD:4}Gen" and so on. The shield-type stamp is
    copied over the last tile of the 盾 stamp, so 盾 is "Sh" and the type is "{PAD:4}Norm".
    The list screen's copies (table 0x021B50F0) allow 2 codes, too few for a pad.
* HP in both STATUS tables is one JP code ({F0:2900}), a wide pre-drawn ＨＰ cell. The
  English entry draws "HP" in the label face like the labels beside it.
* Prefix and truncation reuse get their own string at that site: the 換装 preview draws
  only 2 codes of 移動＋1 ("Mv"), and the level-up window draws 6 codes of
  IDコマンドなし ("ID Cmd"). On the map overview the session number covers the label from
  16 px on, so セッション is "#" there ("# 08B") and "Session" on the operation info.
* 16 px fields (2 renderB tiles, the digit right after) hold one cell. So the move types
  are All / Gn / Sp / Gd / Am / Air, the formation orders are Sc / Hd, and the battle
  preview's guard / wait are Ev / Wt.
* Besides the 89 ZH labels, 37 JP strings that ZH never re-aimed (its kanji showed as is)
  are English too: 装甲 / 盾 / 特殊防御, the terrain types in every table, the detail-panel
  effect labels, セッション / ターン / チーム攻撃, and the save / load messages. 31 more are
  left as they are: symbols and digit tables, the ？ placeholders, Latin already (HP, EXP,
  NEXT, MS, FB), the never-drawn MS特殊能力1–3 (only tested against NULL), and a debug
  string.
* Stage titles (descriptor table 0x175560, 101 × 0x34) go through the same entries. +0x10
  is the save list and the battle / map headers (mode0). Its tightest reader is the
  operation-info header, x 0x58 to the turn number at 0xC0, so ≤ 104 px / 10 codes. 14
  titles use their short form there ("OYW Nightmare"). +0x20 is the chapter card (mode1,
  centred, ≤ 240 px / 20 codes). The stage-number prefixes (+0x0C / +0x1C; the decomp's
  `infoTitleShort` +0x10 and `subtitle` +0x20, the table starting 4 bytes earlier at 0x0217555C)
  are English labels too, all 202 sites: the Simplified kept 前 / 后 there ("03后"), so the halves
  read 03-1 / 03-2, 15A-1 / 15A-2, 19B-1 / 19B-2, X1-1 / X1-2. Readers: the map header and the
  save list draw ≤ 4 codes in 32 px (x 0x38 to the title at 0x58), the title card prints
  "STAGE %s" in a 120 px window (budget 48 px / 4 codes, the JP's widest prefix).
* Title cards centre at 0x80 − 6 × codes, so English titles sit a few pixels left of centre.

## Win / lose conditions

`data/en/conditions.json` holds the 113 conditions (`g_CondTexts` 0x16A418, by condition
number), imported from the master except two kept short (`edited`). `OpInfo_DrawText` draws two font1 lines of at most 18 codes from x 0x10 in a 27-tile
window, so each line is ≤ 200 px / 18 codes.
* A `\n` in the text is a wanted break (two conditions, one a line) and stays where both lines fit.
* Otherwise the build wraps the sentence at 192 px / 16 codes, which leaves room for the cell
  restriction to re-split a line. The gate checks 200 / 18.
* It writes `line1 \0 line2 \0` to a name region and re-aims the table word.

The cell restriction (which multi-letter cells get slots) used to give up after 4 rounds and
fall back to every cell, which overflowed the 858 free slots. It now runs 12 rounds and
fails with the strings that still do not fit.

## Battle barks and their weapon names

**Files and records.** Barks live in 0.bin (23 lines per character), 1.bin (battle-demo
scripts), 1dd.bin, 1de.bin (unit intros) and c4f.bin. Each record is a BtlLine script
(`utils/en_barks.py`, decomp `BtlLine_Next`):
* `00 05 face` and `00 06 plate` open a segment;
* `00 03` closes a row and `00 04` inserts the current weapon's name;
* `00 02` closes a page with more to follow, `00 01` the last page.

A page goes through `BtlLine.line[0x80]` into the message window, which gives 2 rows of
216 px / 32 codes.

**Translation unit and sources.** The unit is the segment, keyed by its Japanese (rows
" / ", pages " // "). `data/en/barks.json` has 6,599 distinct segments:
* 251 from the recomp's battle quotes;
* 6,126 drafted from the Japanese, in 12 batches under the style rules in `docs/EN-barks-style.md`;
* 222 drafted from the Simplified Chinese. These are the debug placeholders
  (「…セリフ@@@」, 「チーム攻撃 固定応答セリフ」) that the Simplified patch filled with real
  lines; the 13 it left as text are literal ("Char Aznable 4", …).

**Build.** The build rewrites every record from its JP structure:
* each segment keeps its face and plate;
* its English is paginated afresh (`en_text.paginate`, the weapon insert measured as the
  longest 31e name);
* pages close with `00 02` / `00 01`, and the record is padded to 4 bytes;
* textless JP records are kept byte for byte;
* the files are repacked, and their arm9 offset tables and resource-size words rewritten.

**Limits.** A record stays ≤ 252 B, or 88 B in c4f. c4f is loaded whole into 1,960 B and 1dd
into 1 KB; 0, 1 and 1de are read one record at a time. 1.bin is also read one record at a
time (`BtlScript_LoadText` → `File_LoadPart`), so its size is free.

**31e.bin**, the weapon names the insert draws:
* the English battle weapon names, fitted to 144 px / 20 codes (230 names, 3,092 B of the
  0x1000 buffer);
* seven JP spellings the name table misses are in `en_barks.WEAPON_EXTRA`.

The bark files and 31e are in `en_dict.ENGLISH_FILES`. A dictionary entry only they
reached in Simplified is free for macros.

**Review.** These drafts are first passes and should be read in context. The drafting notes
flagged:
* romanised attack names (Domon, Master Asia);
* formation names (Ghingham);
* ranks (隊長, 大佐 outside Char);
* the JP typo 愛ける for 受ける;
* the 『』 inner voices (kept as double quotes); the choice option markers 0x0C / 0x0D draw
  as `[` `]` (`CHOICE_MARKS`: no other font1 text uses those cells now);
* "Nu Gundam" / "Uso" spelled in ASCII.

## Special TEAM attacks

`data/en/team_attack.json` holds the 49 records of `data/jp/team_attack.json` (41 distinct
lines), one per record, with the speaker name for reference. These chains use the battle
bark parser (`BtlLine_Next`), not the event VM. So the build treats each record as one bark
segment:
* it keeps the record's `00 05` face and `00 06` plate;
* the English is paginated afresh, 2 rows a page within `line[0x80]`;
* each combination's chain is rebuilt with `en_barks.record` (`00 02` between pages, `00 01`
  at the end).

The 15 chains go into the name regions, and the 15 table roots (0x16AC64 + 28 i, word 0) are
re-aimed. Each root must point into the Simplified bank first. Once all 15 have moved, that
bank (0x0211C630–0x0211CC9C, after the EV fragments) is free and joins the name regions. The
JP pure-ellipsis records become "......", since the JP ellipsis one-byte code may now hold
an English cell. Not live-checked: no save has a team that triggers one.

## Hangar parts

`data/en/parts.json` covers parts 0–29. Each entry has candidate names and one caption. The
JP 予備 spares (30–39) keep their Simplified-build words, by the owner ruling of 2026-12-09.

* **Names.** Each is laid out like a label, with the JP `{01}` lead blank (8 px in mode0). The
  first candidate is taken whose last cell ends by 88 px and that has ≤ 11 codes. That is the
  parts list cell (`TextSprite_RenderMain(1, 13)`, layout.PART_NAME_WIDTH). The map unit-info
  line and the dev-tree hover read the same word. Each name word at PART_NAME_OFFTAB + 4 i is
  `(RAM − PART_NAME_RAM) mod 2^32`.
* **Captions.** `BstgList_DrawPartCaption` copies 5 lines, each closed by `00 03`, and draws
  each with `Text_DrawStringBuffered(.., 10)` in 0x14 tiles: ≤ 80 px / 10 codes. Captions are
  wrapped greedily at 72 px / 9 codes, which leaves room for the cell restriction, and padded
  to 5 lines. A short line maps all 10 columns through the commit cave (see Advance). Each caption word at PART_CAP_OFFTAB + 4 (i + 1) is `(RAM − PART_CAP_RAM) mod
  2^32`.

To make room, `name_regions` also reclaims the Simplified win / lose condition strings, both
lines of each, through the re-aimed `g_CondTexts` words.

## Gallery

The six coupled gallery files (43f / 440 EV review; 322 / 323 character library; b38 / b39
unit library) are repacked by `utils/gallery_titles.build_gallery_files`, the same code the
Simplified build uses. The English build swaps in four functions for the call:
* the text sources (`_ev_text`, `_series_text`, `_gallery_name_text`) read
  `data/en/gallery.json`;
* the encoder (`_name_display`) writes the two-byte cells every mode0 name uses, with `{01}`
  as 0x01.

The data:
* 54 EV titles and 28 series labels, each a list of candidates;
* profile names, from `characters.json` by cid and from `names.json` by the unit's JP name.
  `names` gives gallery-only short forms for the 36 that fit neither.

Each string takes the first candidate whose last cell ends within the reader's budget (EV and
series 104 px, character 88, unit 112) with ≤ one code per 8 px. These files also join
`en_dict.ENGLISH_FILES`, so the dictionary live scan skips them.

## Profile lists

Both おまけ › プロフィール lists are in A–Z order of the names they show (pilot plates, fitted
unit names), behind 12 letter tabs: A-B, C, D-F, G, H-J, K, L, M-N, O-R, S, T-V, W-Z.
`utils/profile_index.py` does the Chinese builds' pinyin sort too; BUILD_GUIDE.md Phase 4b
describes the files, the ARM9 counts and the unlock rule.
* Sort key: lower-case letters and digits, words kept apart; ∀ / ν / α read "turn a" / "nu" /
  "alpha", Ü reads u; a name with no letter (？？？) goes last.
* Groups: 12 runs of A–Z, shared by both lists because both draw the 43a.bin buttons. The
  runs keep the longest tab short (units G, 46 names), then even. A label names the first
  and last letters that occur. `data/en/profile_index.json` stores them and the rows of
  each label (MuzaiPixel 12px, the JP ink 15 / shadow 3). The build counts each tab again
  from the shown names.
* Art: the JP labels come out by the face's own diagonal (constant along x + y). Each label
  is centred on its button. 43a.bin holds 122 tiles and the English title uses most of them,
  so C sits 2 px left and T-V 1 px right; the build picks the fewest, smallest moves.
* Gate `en_profiles`: the order and the ARM9 counts recomputed from the layout's names.
  `en_gallery` finds records by id; `en_images` expects the tabs on 43a.

## System name lists

`data/en/system_lists.json` holds candidates per entry for three lists.
`utils/system_text.build_name_file` rebuilds each list from the Simplified table, with each
English entry swapped in as `hex`. The ARM9 offset tables of 44a / b40 are rewritten.

| list | reader | mode | budget |
|---|---|---|---|
| 44a, free-battle stage names | `FreeBattle_DrawStageNames` | mode1 | 156 px / 13 codes |
| b40, dev-tree system names | `BstgTree_InitSelectList` | mode0 | 88 px / 15 codes (the column box) |
| b74, SE names | `SeMode_DrawNamePage` | mode0 | 48 px / 5 codes |

* Entries kept as JP bytes stay: the `{01}`, ？？？？, SEED and macro entries.
* 1ea, the BGM titles, stays JP by the owner ruling of 2026-12-06.
* The three lists join `en_dict.ENGLISH_FILES`. The dictionary live scan reads only their
  kept `hex` entries (`KEPT_HEX_LISTS`).

## Encyclopedia bios

`data/en/bios.json` holds the 274 character and 239 unit bios from the recomp
(`local/i18n/work/bios-*.tsv`, id `charN` / `unitN` = bio index N), each as its JP pages (`\p`).

* **Reader.** `Prof_DrawBioPage` draws 6 lines a page through `TextSprite_RenderMain(2, 0x12)`:
  font1, 216 px, 18 codes after macro expansion. Lines end `00 04`, pages `00 07`, the record
  `00 01`. One-byte cells and macros work, as in dialogue.
* **Layout** (`T.bio_pages`). Each JP page starts a page; its text fills lines greedily. A page
  over 6 lines splits at sentence ends (abbreviations such as Dr. / Lt. are no end), a
  sentence over 6 lines by lines.
* **Load buffer.** `Omake_LoadCharBio` / `LoadUnitBio` copy a record to `g_AuxWorkBuf`
  (0x0641C000, OBJ VRAM bank B) + 0x3DBC / + 0x3E50. Bank B ends at 0x06420000, which capped
  records at 580 / 432 B; 28 English bios run longer (up to 888 B). With the 32 B OBJ boundary
  (DISPCNT) sprites address only the first 32 KB of the bank, and 0x06408700..0x0641C000 was
  zero on both profile screens. The literal of each loader (arm9 0x9B194 / 0x9B130) becomes
  −0xC000: a record loads to 0x06410000 and may run 48 KB. The 322 list and the unit palette
  data at `g_AuxWorkBuf` stay apart. Emulator: the 888 B and 732 B records load whole and page.
* `g_ProfChrBioPart` / `g_ProfUnitBioPart` hold 1-based part numbers; the offset tables start
  one word before `XL.CHAR_BIO_OFFTAB`.

## Event text

`data/en/event_text.json` holds the 1306 story pages embedded in arm9: EV scenes, briefings,
chapter text (`data/zh/event_text.json` spans). English from the recomp
`content/locales/en/event-text.tsv`, by the JP blocks inside each span joined; 8 more by offset
from `work/stages` (the fork's JP decoder reads 捉 as 抑 + `{00}` there).

* **Staff credits** (stage files, not event text) are narration blocks: `utils/talk_blocks.credit_offsets`
  finds them by their opening routine, `en_text.credit_rows` keeps the source's rows without the {01}
  column pads, and the build writes the block's width, by which the script centres it.
* **One page each.** An entry is a `0x15` page of two rows inside the script stream, locked to
  its length. 33 recomp texts needed two pages; they carry a shorter `edited` text (the recomp
  text stays in `recomp`).
* **Rows.** A row is inline (bytes + `00`) or a pointer line `[u32][0x01 pads]00` into pool B,
  which the briefing hook (cave 0x18F480) follows. Each entry takes the mix that uses the least
  pool B; the slack goes into the last pointer line's pads, or as trailing blanks after an
  inline row. Trailing blanks are codes of that row: past 32 they leave `TextWork.codes` (25 + 18
  froze the route B clear save in v2.2), so such an entry takes a pointer line, whose pads are none.
  A pool string never starts at an address ending in 00.
* **Pool B.** 0x02121000..+0x9AA0 held only Simplified event rows; the stage-title fragment
  above stays. English uses about 25.7 KB of 39.6 KB; the rest is name region `pool-b`.
* **No macros in pool rows.** `Text_PushCode` expands a macro through `Text_ParseString`, whose
  hooked prologue sees a source outside the event region and clears the saved line. The outer
  parse then returns the pool terminator, and `MsgWin_DrawText` reads the page's second row
  from the next pool string (seen in the emulator). Inline rows use macros.
* `en_dict.live_entries` leaves English event spans out of the script-library scan.

## Image text (structured label tables)

`data/en/image_text.json` reletters the 38 graphics files whose Simplified labels are
semantic tables: 35 `atlas_graphics` (hub menus, breadcrumbs, tabs, badges, sort buttons),
`settings_graphics` 3e3 / 3e4 (with the added row Game Speed, `layout` and `add`) and the save / load container c34; 158 labels.

* **Same builders.** `build/en/image_text.py` copies each Simplified table, swaps every label
  text for the first English candidate that fits its box, and runs the fork's own writer on the
  JP file. `utils.static_graphics.TEXT_RENDERER` (None in the Simplified build, which stays byte
  identical) makes the three writers letter a label whole: MuzaiPixel 12 px, stroke 1 and the JP
  shadow 2 (right, below, below-right), English advances instead of 12 px cells.
* **Room.** A label takes its clear rectangle (descriptions: from their pen x; settings buttons:
  the 26 px face; save / load: the narrowest copy). `left` keeps breadcrumbs on their box's left
  edge; `merge` joins 38f's per-glyph boxes. A word up to 2 px over loses them from letter gaps
  of 2+ px (`\x01` marks in the layout), so a blank column stays for its shadow.
* **Tiles.** Repacked files keep their tile capacity. 3b6 (hangar tabs) had one tile too many:
  `limit` 24 keeps every word off the tabs' shared right column (Buy / Sell / Fix / Mod / Tune /
  Scrap). The Simplified tile-count and hash fingerprints are dropped from the English copies.
* **Fixes.** 433's dim breadcrumb also clears index 6 (`label_set`), which the Simplified text
  used to cover. The Latin ＭＳ of ＭＳ開発 (BackStage tab 3d3; breadcrumbs 3a8 / 42e / 433)
  was JP pixel art. `label_set` widens 开发's clear box over it, and the pair is lettered as one
  word, "MS Dev." (`MS开发` in `global`). 3e4's 通常 / 高速 buttons (same hanzi, left Japanese by the Simplified build)
  get English groups (`add`). 3bc's map terrain legend (索敵 map list) gets the same: its
  宇宙 / 地上 / 要塞 are labels added in `add` (Space / Ground / Fortress) beside the Simplified
  殖民地 (Colony).
* **Shield types.** The unit list draws ノーマル / ビームS / ビームC with
  `Text_SetString(.., 4)` into tiles 8 apart and copies each as a 4 x 2 tile rect.
  Text_SetString pads to 4 codes with code 0 (8 px), so "Norm" (21 px, 2 codes) set 37 px and
  5 columns, and its second row took BeamS's first tile (a stray stroke under "Norm"). The
  labels are cut into exactly 4 cells (`{-}`, a cell break: N o r m, B e a mS), 21 / 28 px.
  `BOXED_SITES` in the build and `en_labels` check the pen with its pads against the box.
* **Words.** 進撃 (the Ops submenu item that starts the mission) is "Sortie", as in its
  breadcrumb. On the 配属 buttons (38f, 31 px) 搭載 / 解除 / 移動 are "Load / Unload / Move":
  "Remove" is 32 px.

## OBJ banners and pop-ups

`build/en/obj_text.py` with `data/en/obj_labels.json` reletters eight sprite files: the phase
banner 4a2 (PLAYER / ENEMY / ALLY / OTHER + PHASE) and TURN 4a1, the 撃破 copy 426 (DOWN!!, finished pixels in the style of the JP !!),
HIT! / CRITICAL!! 217, HP HEAL 313, the map pop-ups 31f (SP DOWN, MOVE LOCK, ID LOCK, MERCY,
FULL EVADE), the hub R-tab 431 (Dev. Tree) and the status-mark plates 476 (bgres).

* **Faces.** Banners: Chakra Petch Bold / Bold Italic (OFL, `--chakra`, licence
  `data/font/OFL-ChakraPetch.txt`), rendered at 400 px, scaled to the cap height and
  thresholded. Pop-ups: MuzaiPixel 12 px capitals; 8 px words (217, 476): Fusion Pixel 8 px
  (`--fusion8`). Each word is painted through `generate_obj_labels.paint` with the Simplified
  styles (gradient fill, outline, shadow).
* **Shared tiles.** A tile one drawing shows in two places, or that two words or two banners
  share, cannot carry two different letters: `unshare` gives every drawn place but one a copy
  (a blank tile 0 only under ink), inserted at the end of the tile block, before the palettes
  (`pal_off` moves), and the changed cells get bare-token slot lists after the palettes.
  A run (token 0x4000 | x, then a count) shows tile x that many times
  (`SpriteS_CopyTilesBoundary` 0x0200D9E0), though `ObjBank`'s `Cell.slots` reads it as tile 0.
  A run still all blank is kept as it was (42d's tile 0 is not blank: it holds the strip under
  PRESS START, which showed once the run became tile-0 tokens); a run tile some word paints
  over is counted as one more place of that tile, so it gets its own copy (4a2's gap tile 2,
  under PLAYER and in the gaps of all four phase banners, drew a 3-bar sign there in v2.0.1).
  The Simplified `generate_sprite_labels.unshare` reads runs the same way (489's GAME OVER band
  ends were tile 0 in v2.0). Gates `en_obj_runs` / `obj_run_slots`
  (`utils.obj_bank.run_slot_faults`).
* **File sizes.** The field work area (`Res_LoadToWorkPad` 0x0201F4E0) moves on by the size in
  `g_FileSizes` (u32 per `%x.bin` id at 0x0216BCD4), not the file's: a grown 4a2 lost its tail
  to 4a1, 4a1 to 4a3. `build_rom.fix_file_sizes` writes every resized file's length; gate
  `en_file_sizes`. The Chinese builds do the same since 2026-12-16 (`utils/rom.store_file_sizes`,
  gate `resource_sizes`): their grown 210 / 42b / 489 ... had JP sizes through v2.0.2.
* **OBJ VRAM.** `Map_ShowPhaseBanner` (0x02018DBC) uploads each bank's whole tile block at a
  fixed tile base: 4a2 at 0x100, 4a1 at 0x1C8 (literal 0x02018FB0), the digits 4a3 at 0x1FA.
  PLAYER and ENEMY (like OTHER) also paint the two columns of the shared PHASE tiles left of
  x -12, so 4a2 grows to 211 tiles, past its 200; `build_rom.PHASE_VRAM` moves 4a1 to 0x1D8
  (4a2 216 tiles, 4a1 34, still before the digits). ALLY keeps its own 64 px (8 more tiles
  would pass 216). TURN keeps to the sprite's on-screen part (the sprite starts at screen
  x -4 with 7 rows above the screen). Gate `en_obj_vram`.
* **Testing from a savestate.** A state keeps the ARM9 of the ROM it was saved with, and with
  it the file table: once a rebuilt file changes length, every later file is read from its old
  ROM offset (4a3 read as a piece of 4a2: no turn digit) and `g_FileSizes` is stale. Make a new
  state from the rebuilt ROM (boot, new game) before checking a resized file in the emulator.

## Whole-word sprites and the title menu

* `build/en/sprite_text.py` + `data/en/sprite_labels.json`: LEVEL UP (424 / c2c), SORTIE
  (425), CATCH OK! / CATCH FAIL (4b3; 捕獲 is two 16 px sprites, too narrow for CAPTURE),
  FIRST STRIKE (44f), TOUCH TO START (42b), SESSION CLEAR (48b), GAME OVER (489). Each label
  is the Simplified one (layers, rims, gradient rows, unshare / slot repoint) with an English
  `mask` glyph: Chakra Petch Bold for banners, MuzaiPixel for the small ones. Text stays off
  tiles other animations show (424's decoration rows, 48b's reused tiles 2 / 3 / 60). 424's
  撃破!! tiles are copied from the English 426.
* `build/en/title_menu.py` + `data/en/title_menu.json`: the 42d title / bonus buttons (New
  Game, Continue, Extras, Normal / Special Game, Profiles, Sound, Characters, Units, EV Gallery,
  Back, PRESS START; BGM / SE keep their art). The face under the text is the per-pixel
  commonest non-text index over all buttons (the bar: per column); fill 15, ring 1. Tiles two
  buttons share are unshared first (100 tiles, inserted before the palettes).

## Icon glyphs

`build/en/icon_glyphs.py` + `data/en/icon_glyphs.json` (proposal, under review with the owner):
the 8 / 16 px outlined icons of the weapon rows, status and battle sheets (37c 380 385 421 474
496 49f) become pictograms: P = physical (B stays), burst / crosshair / clip = attack /
accuracy / ammo, gunman / sword, three dots for all = shooting / melee on one / all targets (owner
2026-12-14: P and the pictograms replace the earlier small gun and R / M letters; the weapon
rows then show one 16 x 16 picture per class, below), MAP (16 px,
the dual-use 万 shows ALL above it, both badges drawn by Codex 2026-12-14; their entries carry
"ring": true, so the outline also goes into the ring outside the box where ink reaches its edge) / map pin (8 px) = indirect, chevrons / hourglass / star = evade / wait / all-round, ID badges burst / shield /
dots. Each JP glyph is found by its 0xC / 0xE stroke mask (one-pixel ring clear of strokes,
`places` where a neighbour touches it), the box is cleared to the row's background and the
outline redrawn as the 8-neighbour ring. Also: 艦長 → CAPT (388 / 380 / 45b), 380's category
badges, its 戦闘 / マップ block copied from the English 38d, the 登場作品 caption → Series
(43c / 443), and the pack buttons' icons (215 / 488) through `register`. Design brief for the
pixel art, colours (`pict` letters) and the preview tool: `docs/EN-ICONS.md`.

**Combined weapon-type icons** (`build/en/combo_icons.py`, pictures in icon_glyphs.json `combos`,
designer brief in `docs/EN-ICONS.md`): the JP 射/近 + 単/全 cell pairs become one 16 x 16 picture
(a gunman or a sword; three dots at the lower right for all targets, none for one; drawn by
Codex 2026-12-14). The left cell does not depend on the mark,
so an atlas needs six cells: the JP four (pistol-left, pistol-3-right, sword-left,
sword-1-right, so 近単 / 射全 copy right as they are) plus two new cells in blank map cells
(496 grows 4 tiles: status page; 380: map unit panel, BackStage unit info / assign; 421: battle
preview, team line), and `CODE` points the right-cell copy of 射単 / 近全 at them (StatusScr_DrawWeaponRow,
MapSub15 lower list, both BackStage weapon lists, BtlS preview icons, the team-attack line).
37c / 385 hold a static 射全 pair. Packs: 215's four 24 x 16 pair parts (upper icon per member)
and 488's (enemy team's weapon on the lower screen, left JP until now) get new tiles from the
pool only they (and 215's single 射 近 全 単) use and new map blocks after the file end; the
weapon list rows (BtlSelectWeapon_DrawBG) are rewired to one branch per class, each copying its
pair part at column 0x1B (that BG's rows 0xA-0x11 are cleared first, so the third column is free).
Emulator: status page, pre-battle weapon screen (upper icons, list, 488 enemy icons) and the
battle lower screen checked; all-target cells checked statically in 496 / 380 / 421.

## Bold italic titles

`build/en/italic_titles.py` + `data/en/italic_titles.json` run the Simplified generator's
`paint_title` (build/generate_italic_titles.py: clear box, gradient ramp, kept Latin pieces,
slanted kerning, repack inside the tile budget) with English text in Chakra Petch Bold:
BGM / SE Mode, EV Gallery, Character / Unit Profiles, Session Clear and its six captions
(Clear EXP, Bonus EXP, Supply Points, Clear Time, Captured, Items), Level Up!, Win / Loss
Conditions. The letter size is fixed per title height (capitals-to-descenders fill the JP ink
rows) and `font.maxw` squeezes a title across where the box or the tile budget is short;
`gap` (an optional key of the generator, default 0) adds a word space before a kept piece.

## Battle labels

`build/en/battle_labels.py` + `data/en/battle_labels.json` redraw three battle-screen files
from the JP bytes (the Simplified versions are not used):

* `478` force-HUD faction table: Ship / MS / Player / Ally / Foe in MuzaiPixel 12 px, fill 15
  with a 1 px shadow of 2; the JP ＭＳ art is redrawn in the same face. The row labels start on
  the cell's inner edge (x 142), so "Player" (26 px) fits the 25 px face; its shadow is clipped
  at the border. The JP map shares tiles between the rows: the blank fourth row's left tile,
  and the x 160 column, one tile for all three rows. So `_retile` re-encodes the whole canvas
  into the file's own 55 tiles, reusing flipped tiles (48 needed). The file keeps its size,
  because 478 fills its sub mode 6 cache slot (0x022AAA58–0x022AB748) exactly.
* `48a` terrain legend: Eva / All / Gen / Spc / Air / Gnd / Wtr, one 16 px sprite per column
  (回避's 24 px over two sprites), right-aligned: each label's mark (◎ ○ △ ×) or the
  evasion value follows straight after it, and the next label starts right after the mark. Shown on the map's bottom screen with the faction table when the cursor
  is on empty terrain.
  The words sit 2 px lower than the JP glyphs, so they centre on the marks, the + and the
  digits. ◎ / ○ read as @ / o next to Latin letters, so anims 2 / 3 are redrawn as ★ / ●;
  × (anim 5, impassable) becomes the label face's lowercase x (owner choice 2026-12-13); △
  stays. The marks rank adaptation (g_AdaptIcon {3,3,0,1,2}): ★ best, ● normal, △ poor, x
  impassable.
* `4d5` event-EXP pop-up: EVENT before the JP EXP, Chakra Petch Bold capitals, one mask per
  letter squeezed to about the EXP letters' width with a fixed gap, coloured per row from the
  EXP letters by the Simplified generator's `paint` (both the 96 px pop-up and the 104 px flash).

`python build/en/battle_labels.py --jp JP.nds --muzai MZPX.ttf --chakra CHAKRA_DIR --preview
sheet.png` draws the JP / English sheet.

## BG menu buttons

`build/en/bg_menus.py` with `data/en/bg_menus.json`: the START menu, the turn-end prompt and
yes / no (ARM9 `battle_system_menu`), the unit command buttons (ARM9 `map_command_menu`) and
the packed buttons 486 / 215 / 216 / 210 / 214 / 488. Each Simplified writer runs on the JP
bytes with English: the START menu through `TEXT_RENDERER` (whole MuzaiPixel words, re-tiled by
its writer), the buttons as one or more hand-drawn masks per label (drop shadow added by
`map_command_menu.paint_labels`), centred on the JP ink, clear box = JP ink ∪ English.

* **Shared tiles.** These writers change tiles in place. A command button's text is the four
  tiles x 16–48 (the ends are shared by every button); 隊列 and 個別 also share x 40–48, so
  Form / Solo stay in 16–40 and both clear that column alike. 216's 全機 buttons share their
  first five columns, so "All Shoot" / "All Melee" / "All Avoid" could not be centred as one
  word. `pack_split` (bg_menus.split_shared) gives 近接 (parts 11 / 12 / 25) and 回避
  (13 / 14 / 26) copies of the six shared tiles. The copies go after the pack's chars: the
  block is recompressed, or moved after the end of the file. The re-mapped parts get plain
  blocks after the end of the file. On the command screen (`BtlTgtInfo_DrawFixBG`) the chars
  end at VRAM tile 182 and 183–265 are empty, so the 12 tiles fit. Every button is then one
  word centred on the button (x 8–72), as Individual and Team Attack are. Checked in the
  emulator: menu, weapon list, STAND BY and the battle.
  488's 装甲 tiles: PS / TP / LM in their own columns, "Arm" at one place.
* **Small faces.** 215 (WAIT / OK) and 210 (START!) use Fusion Pixel 8 px: the 待機 button's
  top and bottom rows repeat one tile, so the word has to sit in its middle row. `face_rows`
  "auto" refills each row with the button's own commonest face colour; `clear_more` adds a
  box (map_command_menu, both new keys unused by the Simplified tables).
* **Icons.** Packs take icon_glyphs.json glyphs: the Simplified twins (実 / 単 / 間) through the
  ZH `icons` table, and `pack_icons` adds the glyphs the Simplified kept (215: 攻 命 弾 射 近 全
  待 避 万 and the three ID badges, with their exact match counts).
* **Buttons the Simplified kept JP.** `map_command_extra` adds 交信 → Talk and 全体 → All to the
  command menu table; `pack_extra` adds 215's 回避 → EVADE; `pack_files` adds a whole table for
  4d7 (ID select: 戻る → BACK, 取り消し → CANCEL), 211 (long-range attack confirmation: 攻撃開始 /
  中止 → ATTACK / Cancel, plus its icons through `pack_icons`), 212 (long-range result: icons only)
  and 316 (team-attack tabs: 射撃 / 近接 → Shoot / Melee). image_text.json `tables` likewise adds
  398 (未配属 → Reserve, the formation pilot badge), 46a (map unit-list tags 搭載中 / 未行動 / 行動済
  / 撃破 / 退却 → Aboard / Ready / Done / Downed / Retreat; `clear.fill = "row"`, a new
  `static_graphics` fill for top-to-bottom gradients whose first row is the shadow index) and
  3ac (hangar 完成!! → Done!!). icon_glyphs.json adds 38c (BackStage 攻 / 防 / 他 badges → ATK /
  DEF / SPC) and 475 (the ID badges) to its targets; battle_labels.py redraws 320, the
  special-defence names over a unit (names as ui_names `spdef:*`, tile set rebuilt within the
  270 tiles from 0x2F2; utils/spdef_labels.py, shared with the Chinese editions), and 4af, the
  effect plates of the ID-command cut-in (battle_labels.json `cutin_effects`: Acc +20%, Damage
  Cut ...; utils/cutin_labels.py reads the clean plate back from the JP labels).
  The Chinese editions have had their own 4d7 / 211 / 212 / 316 / 398 / 46a / 320 since
  2026-12-16. 46a's 撃破 and 退却 have strokes 0xC and 0xE, not the table's 15: each label
  carries its own `palette_indices`, or the old letters stay under the new ones (v2.0.2 bug).

## Turn counter

The JP draws the number and then ターン after it, so a plain label swap read "5Turn", with 8×16
digits beside 12 px letters. `build/en/turn_text.py` adds a cave that writes one string, "Turn 5",
in the label's own cells; the stage overview on the sub screen (`SubMode6_DrawTurn` 0x0203A8C4
and its init) and the operation info page (`OpInfo_DrawText` 0x020397D8) draw it from a fixed left
edge. In the save list ターン is part of the card picture (c34): `label_set` in image_text.json moves
the label to the left and a second cave (`save_turn`) draws the digits, or an empty slot's "--",
after it. The Chinese editions keep the JP order (5回合).

## Cheat page

The Simplified patch's 金手指 page (QoL cave, `data/patches/qol/cheat.c`) draws 75 strings over three pages (L/R switch them)
through its `s_str` table with `Text_DrawStringMain` (mode0). `data/en/cheat_page.json` gives
each its English and room; `build_rom.load_cheat_page` finds `s_str` by the Simplified label
addresses and re-aims each entry as a UI label site (gate `en_labels`).

## Gates

The in-game guide (START menu, Guide): `data/en/guide.json`, one line per string of `data/zh/guide.json` with the hash
of the Simplified text; a missing or stale line stops the build. `utils/guide.build_en` sets it in MuzaiPixel, one
letter a glyph inside `guide.bin`, so it takes no atlas cell. Stage names are the chapter cards' (`labels.json`),
the first candidate that fits the title row. check_rom: `en_guide`.

`build/en/check_rom.py` reads everything back from the built ROM:

| gate | checks |
|---|---|
| `en_patches` | the advance BLs, row clamps, show-all counts and the row-clip cave are in place |
| `en_turn` | the turn counter's cave and call sites (below); reads `Turn ` + 0–9, two digits fit the three screens |
| `en_free_slots` | every English ZH-band slot was `zh_empty` in the Simplified ROM, and every one-byte code is free (re-scanned) |
| `en_atlas_cells` | each English slot draws its cell, and its table byte is the cell's width |
| `en_dict` | no kept text reaches a macro entry (live set recomputed from the built ROM, never larger than the Simplified ROM's); every live entry keeps its offset and bytes; every macro reads back as its phrase; English rows reference macros only |
| `en_dialogue_rows` | every laid-out block is in its stage file; every row, with macros expanded through the ROM's own dictionary, reads back as its laid-out text, is ≤ 216 px (by the ROM's own table, and every pixel its cells draw) and ≤ 32 codes; ≤ 2 rows a page |
| `en_stage_left` | no dialogue / script edit keeps a Simplified line unless it is a `todo` entry |
| `en_choices` | option count equals the JP's, each in `0C … 0D`, each ≤ 192 px |
| `en_cutins` | 1dc.bin matches its offset table and size word; every English record reads back as its rows; pages fit `msg[0x40]`; records ≤ 255 B |
| `en_iddetails` | every map-menu detail read through DETAIL_OFFTAB (macros expanded) equals its lines; ≤ 3 lines, each ≤ 208 px and ≤ 32 codes |
| `en_barks` | 31e keeps JP's index, every name reads back, size word; each bark file matches its table count and size word, records within their readers, c4f / 1dd within their buffers, textless records unchanged; walked as `BtlLine_Next` does, every segment keeps its face and plate and reads back as its laid-out rows; ≤ 2 rows a page; a page with the longest weapon name fits `line[0x80]`; a row with it ≤ 216 px / 32 codes |
| `en_team` | each of the 15 TEAM roots, walked as `BtlLine_Next` does: every record keeps its face / plate and reads back as its laid-out rows; ≤ 2 rows a page within `line[0x80]`; a row ≤ 216 px / 32 codes |
| `en_effect_banks` | 1da / 1db / 1df / 1e0 each fill their status-screen slot; through both reader tables every record reads back its laid-out lines (file or ARM9), two-byte cells, each line ≤ 72 px / 9 codes (1da, 1db) or 208 px / 26 codes (1df, 1e0) |
| `en_parts` | parts 0–29: each name word (b6e base, wrapping) reads back as its units (`{01}` blank, two-byte cells), last pen + 12 ≤ 88 px / 11 codes; each caption word (b6f base) reads 5 lines closed by `00 03`, as laid out, two-byte cells, ≤ 80 px / 10 codes |
| `en_gallery` | the 54 EV titles (440 → 43f) and every character / unit library record (322 → 323, b38 → b39), found by id: id, name and series read back as laid out (`{01}` blanks, two-byte cells), last pen + 12 within the budget, ≤ one code per 8 px |
| `en_bios` | both bio loader literals load to 0x06410000; every record through both offset tables reads back, by `Prof_DrawBioPage`'s own scan, as its laid-out pages (macros expanded), lines ≤ 216 px / 18 codes, ≤ 6 a page; sentinel and size word match the file |
| `en_events` | every English event entry: one `0x15` page of the Simplified length, rows inline or pointer lines into pool B (no 00 byte in the address, 0x01 pads, macro-free pool row), read back as laid out, ≤ 216 px / 32 codes |
| `en_images` | every structured image-label file (atlas / settings / save-load) and every OBJ banner file, the START / command-menu ARM9 art and every packed button file in the ROM equals its English rebuild; every label is English (ASCII) and within its room, as laid out |
| `en_guide` | guide.bin equals a fresh build of data/en/guide.json, the START menu hooks and the resident guide code are in place |
| `en_profiles` | 322.bin / b38.bin in A–Z order of the shown names (unlock bits unchanged); the ARM9 tab counts of the 12 groups |
| `en_file_sizes` | `g_FileSizes` (0x0216BCD4) holds every `%x.bin` resource's real length |
| `en_lists` | 44a / b40 (through their ARM9 offset tables) and b74: every English entry reads back as laid out (`{01}` blanks, two-byte cells), last pen + 12 and codes within its list's budget |
| `en_conditions` | every `g_CondTexts` word: pointer below 0x02190000, both lines read back as laid out, two-byte cells, each line ≤ 200 px / 18 codes |
| `en_labels` | every re-aimed UI label site: pointer below 0x02190000, reads back as its laid-out units (two-byte cells and 0x01 blanks), last cell's pen x + 12 and the code count within that site's budget, by the ROM's own advance table |
| `en_names` | every re-aimed pilot / unit / weapon / ID-name / ID-summary / skill / special-defence / terrain pointer: in its band, decodes to its fitted text, two-byte cells only, last cell's pen x + 12 within the field; ID names within `id_ok` on every truncating surface; the 18 `g_SpDefNames` entries differ in their first 4 bytes, and every special-defence name matches one |
| `en_stage_cap` | every stage file ≤ 0x13400 |

## Last build (2026-12-12)

Base: the Simplified ROM from fork `98f7d66`.

**Dialogue:**
* all 101 stages are English;
* all 26,339 dialogue lines and the 523 script-edit lines, 26,862 blocks in 27,025 pages,
  171 blocks split;
* the 8 choices keep their option count;
* 1,779 dictionary macros; largest stage `_STG21A` at 77,774 B.

**Cells:** 130 one-byte and 839 two-byte; 754 multi-letter cells allowed.

**Names:** 562 names as 285 strings. They went into Simplified name bytes (199), the atlas
tail (54) and the ID-detail tail (32).

**Checks:**
* all 8 gates pass. Corrupting one byte of a macro fails `en_dict` and 609 rows of
  `en_dialogue_rows`;
* mds-runner new game, before and after macros: the STG00 opening, 70 pages through the choice and the first battle, reads the same and
  draws English with the one-byte cells, choice brackets and English plates.

The structure gates of `test/run_static.py --edition en` (`ENGLISH_GATES`, those that compare with the JP
ROM instead of the Simplified text) run on the English ROM as well: resource sizes, code changes
(`test/golden/arm9_allowed_regions_en.json` lists the English patches), stage scripts (a run of display
blocks counts as one, since a long block is built as several), grown files, sprite cells, bark framing.
`build/build_editions.py` runs both and then the live tests.

## Build

```
python build/build.py ...                       # the Simplified ROM first
python build/en/import_recomp.py --jp JP.nds    # only when the recomp text changed
python build/en/build_rom.py --jp JP.nds --zh-rom sd-gundam-g-generation-zh.nds --muzai MZPXorig.ttf \
    --chakra CHAKRA_DIR --fusion8 fusion-pixel-8px-proportional-zh_hans.ttf
python build/en/check_rom.py --rom sd-gundam-g-generation-en.nds --jp JP.nds \
    --zh-rom sd-gundam-g-generation-zh.nds --muzai MZPXorig.ttf \
    --chakra CHAKRA_DIR --fusion8 fusion-pixel-8px-proportional-zh_hans.ttf
```

`work/en/summary.json` holds the counts, the shortened names and the patch log.
`work/en/layout.json` holds every block's pages, the slot map and the plates.

## Not yet English

An audit on 2026-12-13 compared every NitroFS file of the JP, Simplified and English images:
no file keeps Simplified bytes, and every BG canvas, packed button set and UI OBJ bank that
all three leave identical was rendered and read. What stays JP on purpose, both by owner ruling
2026-12-13: the title screen's licence notice (42c, © 創通エージェンシー・サンライズ…; kept as the
licensors wrote it) and the attack-animation brush kanji (b72 石破天驚; lettering like this stays
as drawn). The mecha / ship sprite banks hold no text. Nothing else is left to translate.

The 外 glyph of the icon sheets (380 tile 0x31, 421 tile 18) has an English X too (icon_glyphs
`外`), though no screen shows it: 380 is loaded only at column 0x20, row 0 (mui_G, cmd_E, bs_H)
and no `SubBgMap_CopyRect` reads its tile 0x31; 421 is loaded only at row 0x18 (bfx_H, bfx2_E)
and the copies read only tiles 0–3 and 7–10. 421's tile 15 is a star and tile 14 a small
I-over-D, neither text.
475 (the ID Atk / Def / Spc badges, already English) is loaded at row 0xA of the team / ship
panel (sub mode 14), which reads only rows 0–7 (476 and 474), so no screen shows it either.

The pilot name also appears outside the plate. Seen in the emulator (2026-12-13): the Organize
list roster gives it 88 px (x 8 to the level icon at x 96) and the status panel 88 px (x 62 to
PILOT); the longest English pilot name is 79 px ("Sr. Gov't Official A"), so all fit.
