# Project rules (binding for every agent/session)

## THE philosophy: the JP ROM is the single source of truth

Everything the game shows comes from the JP ROM.  The repo is organized around
that fact as a **one-pass transform with one extraction path**:

```
JP ROM ──► build/extract_data_from_game.py ──► data/jp/   (generated ground truth:
                (utils/extract/ = THE                      every record + its ROM address)
                 extraction path)                              │
                                                               ▼
                                                 data/zh/  (human-owned mapping:
                                                            address/id -> translation)
                                                               │
             build/build.py  =  JP ROM + data/zh + charmap/font/patches ──► ZH ROM
             build/build_guide.py  =  extractor + both ROMs ──► 攻略.html (review)
```

* `utils/extract/` is the ONLY code that knows how to read game data out of the
  ROM: `layout.py` owns every table address/record geometry (single home — the
  write-side appliers in `utils/arm9_layout.py` patch with the SAME constants);
  walkers decode per-surface.  `data/jp/` is its committed, gate-verified dump —
  regenerate with the CLI, never hand-edit.
* `data/zh/` holds ONLY translation decisions, keyed by the extractor's
  addresses/ids, grouped like the dump (units / characters / stages / files /
  ui / event_text / placements).  JP text is NEVER duplicated there — it is one
  lookup away in `data/jp/` under the same key.
* Curated knowledge the bytes cannot provide (bio ownership, stage speaker
  attribution) lives in `data/extraction/` as explicit extractor inputs.

When you find a bug, fix it **at its source of truth**, never by a downstream
patch-over-a-patch step:

* wrong translation        -> edit `data/zh/` (the mapping); story, name, quote and library
                              text: edit the master and import (docs/TEXT_MASTER.md)
* wrong/missing JP record, wrong address, missing category
                           -> fix `utils/extract/` and regenerate `data/jp/`
                              (the reconciliation contract below tells you when)
* wrong/missing glyph      -> fix `data/font/atlas12.bin` generation and
                              `data/charmap.json`
* wrong encoding behavior  -> fix `utils/text_codec.py` / `utils/data_files.py` /
                              `utils/arm9_layout.py` so the encoder can not emit
                              the bad bytes again (per-surface rules live IN the
                              encoder, not in fixer scripts)
* wrong slot identity      -> fix the charmap + atlas together, then re-encode the
                              affected sources in place

**Never** structure work as "build the old/broken output first, then run a fixer
over it".  One-off migration scripts (historically `audit/tools/*.py`) may be
used ONCE to rewrite the committed sources, but the resulting repo state must
build correctly stand-alone; the fixer must not become part of the build path.

## The reconciliation contract (nothing lost, nothing missed)

`build/reconcile_extraction.py` (gate `zh_reconciliation`) enforces BOTH
directions, permanently:

1. every committed translation key in `data/zh` maps onto an extracted JP
   record — an unmatched key means the extraction algorithm has a gap: **fix
   the extractor, never drop the record**;
2. the extractor's universe covers the static gates' own independent JP-ROM
   scan — text the gates can find but the dump misses = extractor bug.

Gate `extraction_fresh` keeps `data/jp/` honest (committed == fresh run).
After improving extraction: regenerate the dump, review the git diff, run the
reconciler, commit dump + code together.

## Encoding safety rules (hard-won; do not relearn by shipping bugs)

Two fonts, one byte grammar (see `docs/TEXT_SYSTEM.md`):

* **renderA-direct surfaces** — every slot renders from the 12x12 atlas; one-byte
  codes 0x20..0xDF are fine (atlas low slots are ZH-patched): stage dialogue, barks,
  cut-ins, library banks, `data/zh/placements/briefing_blobs.json`,
  the ID effect details (source `data/zh/idcmd_details.json`, packed by
  `build/encode_idcmd_details.py`) (and `data/zh/event_text.json`
  payloads are script records, not text).
* **Trampoline surfaces** — slots < 2196 render from the renderB 8x16 JP UI font
  whose charset DIFFERS (atlas 206=兵, renderB 206=無; full table:
  `data/renderb_charset.json`, identified with word-level proof): the four battle
  effect banks (`1da/1db/1df/1e0` = `data/zh/files/battle/{ability_cards,
  command_effects,special_abilities,special_defenses}.json`: `zh` is renderB
  text in the notation of `utils/renderb_names.encode_bank`, `zh_hex` its
  encoding and the build input — never a renderA token; the banks are PACKED: an
  edit lies inside one JP record and may outgrow its run, the build rewrites both
  arm9 offset-table copies, `utils/data_files.bank_layout`; no file outgrows its
  JP size (fixed back-to-back load slots), so the longest records move to the
  ledger's `effect_bank_overflow` block of pool A, packed by
  `build/encode_renderb_names.py --jp`, each table word then the distance from
  its reader's base `layout.EFFECT_BANK_BASES`), the hangar parts banks
  (`b6e/b6f` = `data/zh/files/hangar/*`: `zh` only, the same renderB text, encoded
  at build time, `utils/data_files.MODE0_TEXT_FILES`; the 10 予備 spares keep
  their JP bytes via `jp_off`/`jp_len`; the b6f captions are full 5-line records
  packed by `build/encode_renderb_names.py` into the ledger's `hangar_captions`
  block of pool A, the build re-aiming the caption table 0x16B518; all 40 b6e
  names likewise live in the ledger's `hangar_names` block, table 0x16B474
  re-aimed, b6e left JP, the unit-detail reader's heap-copy base re-pointed at
  the resident one by a code patch, `layout.PART_NAME_RAM`) and
  `data/zh/placements/{resident_caves,ui_names_bank,
  battle_name_pool,post_dict_labels,retired_atlas_labels,atlas_tail_labels}.json`.
  **This includes EVERY name pool / label placement**: unit, weapon, pilot and
  ability nameplates, ID-command summaries — all strings reached
  through table `ptr`s live in those placements and render on the trampoline
  (proven the hard way: one-byte `0x11 'D'` rendered き on a nameplate; a
  JP-band-minted 佛 rendered 恩 in 多佛炮).  On these, plain text must encode as
  **two-byte ZH-band tokens (slot >= 2196)**; a one-byte value is legal only if
  the record's ORIGINAL (JP/HEAD) payload already used that byte (structure or
  renderB-meaning, e.g. 0xD9=！ 0x7C=… 0xDB=・ 0xD8=？ 0x7A=、 0x92=近).  A new
  one-byte CJK/ASCII token there = garble (wrong JP glyph) or a sunk/thin
  misaligned glyph.
  **Exception — translated char-DB pilot names**: the Chinese story dialogue's and battle quotes'
  speaker plate redraws them in 12px through the table of `utils/speaker_plate.py`
  (renderB cell → the character's registered atlas cell; every pilot-name character
  is a renderA character too), so the original-payload one-byte allowance does NOT
  apply — pilot names must be pure ZH-band (no one-bytes, no F-refs, no JP-band;
  enforced by `pool_trampoline_tokens`; the table by `dialogue_nameplate_geometry`).
  `text_codec.encode()` takes `surface=` + `allowed_one_bytes=`; `slot_of(surface=
  "bank")` refuses JP-band registrations; the `bank_onebyte_regression`,
  `pool_trampoline_tokens` and `offline_coverage` gates enforce all of this.
* **Two independent code tables, one per font path** (2026-12-09, docs/TEXT_SYSTEM.md
  §3 "Two independent code tables"): mode1 readers encode with the renderA table
  (atlas), mode0 readers with the renderB table (renderB charset + the 8×12 name face).
  Every mode0 string — names, summaries, skills, labels, terrain, the save-list /
  battle-header stage titles, the gallery, the dev-tree / SE lists, the 金手指 page —
  is encoded by `utils/renderb_names.encode`; a string two readers of different modes
  share gets one copy per table (the chapter card keeps the atlas copy, the save list
  its own renderB string).  Gate `surface_table_isolation` fails any mode0 field that
  draws an atlas cell.
* **ID-command NAMES are the one all-renderB surface** (docs/TEXT_SYSTEM.md §5):
  `utils/idcmd_names.py` builds them from `characters.json` `ids[].name.zh` into
  the retired-atlas name bank, every Chinese character drawn from a renderB slot
  registered in `data/font/idname_glyphs.json` (8×12 MuzaiPixel cells, 8px
  advance, full JP-length lines truncated by the game).  Those JP-band slots
  belong to the names: no other text may draw an allocated one (gate
  `idcmd_name_glyphs`), and a name edit that adds a character reruns
  `build/generate_idname_glyphs.py`.
* **`data/zh/event_text.json` lines are of two kinds** (`utils.text_codec.iter_event_lines`):
  inline text `…00`, and pointer lines `[u32 → pool B][01 pads]00` that the briefing hook
  (cave 0x18F480; source / pointer ranges at arm9 0x18F4C4 = `BRIEFING_SOURCE_RANGE`,
  `BRIEFING_POINTER_RANGE`; the source range spans the whole inline story-text region
  0x1985A4..0x1AD75E, EV replay scenes included) follows into `placements/briefing_blobs.json`.  A pointer is
  NOT text: never token-rewrite, sweep or re-encode its bytes.  Phase M3's mode1 move did
  exactly that (a 4-byte address read as glyph tokens), silently redirecting 14 briefing
  lines into the wrong string (2026-12-07; restored from 3e19ff2^).  Every tool that edits
  event payloads goes through `iter_event_lines`; gate `briefing_pointer_targets` checks
  every built pointer lands on a string start (or after its 0x01 pads).  The pointer
  window covers all of pool B (0x02121000..0x0212B3D8): an entry that outgrows its span
  moves to the pool's free tail and its pointer line is re-aimed (address bytes never
  0x00 / 0x15).
* Never emit 2-byte tokens with low byte 0x00; 0x15-low only outside stage scripts.
* Digits/`+`/`%` on trampoline surfaces: use the ZH-band atlas glyphs
  (`+`=4158 `2`=4159 `0`=2680 `4`=2939 `%`=3001 …), NOT renderB digit bytes, or they
  render baseline-sunk next to 12px glyphs (the "NT等级4 / +20 misalignment" class).
  Every ZH-band Latin letter, digit and `% + - ( )` draws proportionally there
  (left-bearing duplicate, advance ink width + 2) from `utils/trampoline_latin.py`;
  a new Latin slot in the charmap joins the table automatically (capacity 64), and
  every width model takes its advances from that module, never a local table.
  The Latin glyphs are the original game's renderA dialogue-font cells
  (`data/font/latin_glyphs.json`, regenerated by `build/generate_latin_glyphs.py
  --jp <JP ROM>`, never hand-edited); a new Latin char takes the JP glyph too.
* **The in-game guide** (攻略 in the map START menu) brings its own glyphs: `data/zh/guide.json` (corpora
  `data/zh-hant*/guide.json`, English `data/en/guide.json`) becomes the ROM file `guide.bin`
  (`utils/guide.py`), with the atlas cells copied in and the missing characters drawn by
  `build/generate_guide_glyphs.py`.  Its text is never a renderA token and no use of an atlas cell.
  A changed `data/zh` line needs its Traditional and English lines too: the English build stops on a
  stale one.  Code: `data/patches/qol/guide.c` (resident) and `guide_page.c` (in guide.bin); after an
  edit, or a new string in `utils.guide.UI`, rerun `data/patches/qol/build_cave.py`.  Gate `ingame_guide`.
* Trampoline 12x12 glyphs are baseline-anchored at **penY+3** by the cave patch
  (`data/patches/code_patches.json` @0x11A2A0) so atlas ink-bottom == renderB
  ink-bottom (row 14 of the 16px line box); `test/render_oracle.py` mirrors this.

## Glyph minting / slot registry (charmap + atlas move together)

* **The renderA table is one cell per character, laid out canonically**
  (`data/charmap.json two_byte_zh`, `build/relayout_renderA.py`, 2026-12-09):
  the **ZH band** (>= 2196) holds every character a trampoline reader draws
  (177 today: the non-hanzi, the unproven label pools, the support cave's 攻 /
  全) plus the mode1-only hanzi that already live there, packed from 2196 with
  no hole (non-hanzi first, then hanzi in code-point order; hazard slots with
  token low byte 0x00/0x15 skipped), the free cells one run above it; the
  **renderA-only block** (JP band, 755..2195 today) holds, in code-point
  order, hanzi only mode1 readers draw, in the highest JP-band cells no text
  draws as a JP glyph: it ends at 2195 right under the ZH band, so the table is
  one run, and its headroom (the free JP-band cells) lies below it.  A
  mode1-only hanzi draws the same from either band, so a re-layout keeps it
  where it is and moves a character only when a new trampoline use forces it
  into the ZH band, or when the band would keep fewer than 860 free cells
  (`relayout_renderA.ZH_FREE`: the English edition letters its text in them):
  then mode1-only hanzi go to the block, never one ui.json or the BackStage
  menu help draws.  The block's only holes (42) are hazard slots and cells
  original JP text still draws (mode1 pointer-site strings, the weapon list
  header, JP kanji a DICT_TEXT entry keeps).  What counts as a use
  (`relayout_renderA.usage`): a mode1 string or token, a painter's label, a
  ZH-band token of a label pool — never an annotation (`text` / `zh` beside a
  `payload_hex`, ui.json labels) and never renderB text (names, gallery,
  description banks, hangar parts, name lists); a character with no use is
  unregistered (test_renderA_layout).  No
  side tables: `two_byte_zh_bank`, `slot_chars_extra` and the glyph layers
  (`stage_title_glyphs` / `bio_glyphs` / `mode1_glyphs`) are retired.  Two encode
  views (`utils/text_codec.encode_tables`, `Charmap.stage_zh` / `bank_zh`):
  renderA = `one_byte` + `two_byte_zh`; bank = its ZH-band part (trampoline
  surfaces and every source that is not MODE1_ONLY, the dictionary string edits
  included).  A rewritten DICT_TEXT string edit and the library weapon names
  draw every hanzi from its registered cell, never the JP cell of the same
  character (2026-12-09: 失败 / 可动光束炮 drew 失 / 可光束 from JP cells, which
  mixed two faces and pinned ~110 JP-band cells; gate
  `zh_prose_registered_glyphs`).  Encode with the surface's
  view; never borrow, never reword around a missing cell.  Gates
  `charmap_surface_tables` (no Chinese payload outside MODE1_ONLY draws a block
  slot), `glyph_identity_consistency` (every character its own distinct cell)
  and `test/test_renderA_layout.py` (packing, order, block scope) hold it.
* `jp_slot_chars` = the JP ROM's own identity of every JP-band cell, verified
  against the JP bitmaps (coverage denominator — a JP-band slot keeps its
  truthful JP label even when the block uses it).
* **Every unregistered JP-band cell (224..2195) of the atlas equals the JP ROM's
  own cell** (gate `jp_band_cells`).  `build/regenerate_gamehanfont_atlas.py`
  requires `--jp <JP ROM>` and restores any drifted cell; a cell may differ only
  because a registered character owns it.  Never repaint a
  JP-band cell by hand (2026-12-08: 95 unrecorded repaints, e.g. 946 讐→重,
  were restored).
* **A hanzi in Chinese text is encoded ONLY through its surface's table** (cells the
  regenerator draws from the character itself).  Never through a native JP-band
  cell: it is a JP glyph (844 draws 拶, not 授), and mints repaint it (1136 = 衍,
  not 浅).  `Charmap.slot_of` returns None for an
  unregistered hanzi and the build stops: register the character, never reword
  around it.  Gate `zh_prose_registered_glyphs` holds committed renderA prose
  (dialogue, briefings, event lines, cut-ins, titles, `{SLOT:n}` in banks) to it.
* A new hanzi gets a cell by registering it in `two_byte_zh` at a free cell
  (the first free ZH-band slot; a block hole for a mode1-only character),
  then `build/relayout_renderA.py <built> --jp <JP ROM>` (re-packs the table
  and re-aims every payload token, text regions only: stage script blocks after
  `33 02 00 0x` / a block end, event_text inline lines — never pointer lines —
  asserting each region decodes the same) and
  `build/regenerate_gamehanfont_atlas.py --fusion … --jp <JP ROM>`
  (Fusion Pixel 12px, the same bitmaps as GameHanFont, so `--ghf` is optional; drop-shadow grammar per
  docs/TEXT_SYSTEM.md; non-hanzi cells come byte-exact from
  `data/font/nonhanzi_cells.json`, free ZH cells are blank), then
  `build/generate_latin_glyphs.py --jp`, the regenerator once more (Latin hash),
  `build/encode_idcmd_details.py`, `build/encode_renderb_names.py --jp <JP ROM>`, and verify
  the crop.  A character a bank / non-mode1 source starts using moves into the
  ZH band on the next relayout.  Terminology and
  name-variant rulings live in `data/term_sweeps.json`: `build/sweep_terms.py`
  applies them, gate `term_sweeps` enforces them (docs/TRANSLATION_GUIDE.md §2b).  Non-hanzi cells (e.g. β) are copied from a proven
  bitmap cell byte-exact into `data/font/nonhanzi_cells.json`.
* Name glyphs (ID-command names, pilot / unit / weapon names, ID summaries and
  pilot-skill names) are not atlas
  cells: they live in renderB slots owned by `data/font/idname_glyphs.json`
  (identity reuse, else laid out in code-point order over the token-scan-proven
  unused slots in ascending order, so the allocation is one run from the bottom
  and the free cells one run above it — gate `idcmd_name_glyphs` (4b); the scan counts the JP bytes the mode0 files keep, read from the
  JP ROM — 2026-12-09: the 予備 caption template lost 説 to an allocation that
  could not see them); never hand out one of those
  slots to other text.  A JP-form slot whose every use should read Chinese (DICT_SYS
  macros included: 反応 → 反应) is redrawn through `utils/idcmd_names.VARIANTS`
  (docs/TEXT_SYSTEM.md §5 "Variants"), never by editing the read-only macro.  After editing a name's `zh`, run
  `build/generate_idname_glyphs.py --font MZPXorig.ttf --rom <built> --jp <JP ROM>`
  then `build/encode_renderb_names.py --jp <JP ROM>`.  The four description banks
  (1da/1db/1df/1e0) and the hangar parts are renderB text too: edit their `zh`
  (name-face hanzi, native kana / Latin / digits, `{00}{03}` line break,
  `{F0:n}` DICT_SYS macro, `{NN}` / `{SLOT:n}` a native renderB glyph), then run
  the same two tools (the second refreshes the banks' `zh_hex`; gate
  `idcmd_name_glyphs` (5b) holds `encode_bank(zh) == zh_hex`).
* Glyph and pool headroom: `python -m utils.capacity <built> --jp <JP ROM>` (gate
  `capacity_headroom`).  A renderB slot is taken only by mode0 text; mode1-only
  sources (`utils/capacity.py` `MODE1_ONLY`) read the atlas cell of the same number.
* Growing a pooled string: ui bank heap-safe gaps, resident-cave zero runs, then
  ledger-vacated spans (`data/zh/placements/relocation_ledger.json` is the
  anti-double-allocation record; NEVER hand out pool bytes without going through it).
* The `zh` fields of `data/zh/units.json` / `characters.json` are ANNOTATIONS
  mirroring placement bytes: regenerate them with the per-surface decoder
  (trampoline: renderB for one-byte, ZH-band for 2-byte) — a stage-decoder sync
  writes false 来/メ pollution.  Exception: the strings of
  `utils/renderb_names.py` (pilot / unit / weapon names, ID summaries, skill
  names) are encoded FROM `zh` (renderB name face); an in-place summary / skill
  entry with no zh source is encoded from its placement `text`.

## Verification (what "done" means)

`build/build.py` from a clean tree (strict manifest verify; refresh via
`build/refresh_manifest.py` after intended data changes), then:
1. `test/run_static.py <rom>` — ALL gates (the last, `unit_tests`, runs `test/test_*.py`), including the ratchets
   (`translation_coverage`, `unit_weapon_names`, `id_command_names`,
   `bank_onebyte_regression`, `autoload_bank_loader_safety`),
   `pool_trampoline_tokens` (zero JP-band 2-byte
   tokens in any referenced name-pool string), and the architecture gates
   (`extraction_fresh`, `zh_reconciliation`);
2. `test/coverage_render.py <rom> --out /tmp/coverage` — offline render of EVERY text
   line via the pixel oracle (`test/render_oracle.py`, parity-anchored to live emulator
   by `test/test_render_oracle_parity.py`); zero new algorithmic findings;
3. `build/live_tests.py <edition>=<rom> …` — each path once: boot + golden dialogue and the
   opening story up to a battle cut-in on every edition, each smoke stage on one edition, the battle skip at
   double speed on both code builds (`--full`: everything on every edition).  Keep it short: read in the
   decompiled code what a change can reach, and add a live case only for a path that none covers;
4. for text-surface changes: a live screenshot of the affected surface
   (`test/live/drive_id_page.py` for ID/ability pages), or an oracle render when the
   surface is not reachable by harness navigation.
`build/build_editions.py` does all of this for the four editions (the English ROM: `build/en/check_rom.py`
and `run_static.py --edition en`); `build/make_release.py` packs a release and refuses an unready one.
The deliverable must be byte-reproducible, and the sha1s the documents quote (main + pad32m) must match
the actual build output — they are the user's verification anchor: `build/refresh_manifest.py` writes
them (`utils/doc_hashes.py`), gate `documented_hashes` holds them.
A data file that outgrows its JP size needs its load address looked up and a row in
`test/golden/grown_files.json` (gate `grown_files`); a new English code patch a row in
`test/golden/arm9_allowed_regions_en.json`.
Scaled judgment (glyph identity, naturalness) fans out to subagent fleets over
`coverage_render.py --sheets` output — never to a human playthrough.
See docs/TESTING_APPROACH.md §3.5.

## Repo layout (what ships and why)

* `data/jp/` — GENERATED JP ground truth (extractor output; gate-pinned fresh).
* `data/zh/` + `data/charmap.json` + `data/renderb_charset.json` + `data/font/` +
  `data/patches/` + `data/extraction/` + `data/manifest.json` — the transform
  inputs; `manifest.json` pins every component + output hash.
* `data/zh-hant/` — the Traditional Chinese (Taiwan) corpus, one entry per
  `data/zh` string; not read by the build yet (docs/ZH_HANT.md).
* `build/` — `build.py` (the ROM build), `extract_data_from_game.py` (THE dump
  CLI), `reconcile_extraction.py` (the completeness contract),
  `refresh_manifest.py`, `build_guide.py` (攻略.html review guide).
* `utils/` — `extract/` (the extraction package incl. `layout.py`, the single
  geometry home), `text_codec.py`, `arm9_layout.py`, `stage_text.py`,
  `data_files.py`, `rom.py`.
* `test/` — the full verification stack (static gates, pixel oracle + parity test,
  offline coverage renderer, live harnesses, `test/golden/` baselines).
* `docs/` — architecture references (TEXT_SYSTEM, ROM_STRUCTURE, STAGE_FORMAT…);
  `docs/TEXT_MASTER.md`: the story and name text has one source, sdgundam-recomp
  `content/locales`.  The Simplified text is imported from it by `build/import_zh.py`: change such
  a line THERE and import, never in `data/zh` (NDS-only wordings: `data/text_master.json`).  The
  other editions follow; `build/import_master.py` reports how each differs.
* `audit/` — REMOVED (purged from all history 2026-07-22).  It held OPTIONAL,
  fully-removable historical analysis / one-time-migration scripts (incl.
  `migrate_zh_layout.py`, the applied data/zh migration) and the applied-audit
  evidence; nothing in `build/`, `utils/`, `test/` or `data/` ever depended on
  it.  Its durable knowledge lives in the docs: terminology rulings ->
  docs/TRANSLATION_GUIDE.md §2b; campaign lessons/procedures ->
  docs/LESSONS_LEARNED.md §G; binding rules -> this file.

Follow these instructions exactly. When working in subdirectories not listed above, check for additional project instruction files (AGENTS.md, Claude.md, etc.).
