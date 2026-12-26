# DATA_FORMATS — schema reference for `data/`

The JP ROM is the single source of truth; `data/` holds its two derived sides
plus the shared glyph system. Global conventions:

* JSON is UTF-8, `ensure_ascii=False`, `indent=1`; offsets/pointers/ids are `"0x…"` hex
  strings unless noted; `*_hex` fields are raw bytes in lowercase hex.
* `zh`/`zh_text` fields are human-readable translation text; where a sibling
  `zh_hex`/`payload_hex` exists, the **hex is the canonical build input** (the encoded
  form is the artifact; the text is the view). Where no hex sibling exists, the text is
  re-encoded at build time through `utils/text_codec.py` and must round-trip.
* Text fields may contain escapes produced by the codec: `{00}` separator/pad, `{01}`,
  `{03}`, `{04}`… control bytes, `{F0:n}` dictionary macro n, `{SLOT:n}` glyph slot
  without a charmap character (`{B:n}` = unidentified renderB glyph in data/jp).
* Table geometry (bases, strides, field offsets) lives ONCE in
  `utils/extract/layout.py` — data files carry only keys and values.
* Every builder self-checks its output sha1 against `manifest.json`.

## jp/ — the extracted ground truth (generated; never hand-edit)

Output of `build/extract_data_from_game.py` (see `data/jp/README.md` for the
per-file inventory). Every record carries its exact ROM location — `ptr_site`
(the pointer word's file offset), `off`/`len` (the string bytes), or
`record`/`index` (table keys) — plus a loss-aware per-surface transcription.
The `extraction_fresh` gate pins committed == fresh; `build/reconcile_extraction.py`
(gate `zh_reconciliation`) proves every zh key maps onto a record here.

## extraction/ — curated extractor inputs

Knowledge the bytes cannot provide: `library_bio_map.json` (encyclopedia bio
index → owning cid/utid; no in-ROM index table exists) and
`stage_speakers.json` (per-block speaker cid + real player forks; `narration` = the game
shows no nameplate; the extractor refuses a cid the script contradicts).

## manifest.json

```jsonc
{
 "source_rom":        {"sha1": …, "size": …},   // the Japanese dump the build requires
 "output_rom":        {"sha1": …, "size": …},   // the translated ROM
 "output_rom_padded": {"sha1": …, "size": …},   // the 32 MiB padded variant
 "components": {"arm9": sha1, "_STG00.bin": sha1, …}   // all 129 built components
}
```

## charmap.json (→ `utils/text_codec.py`)

| key | mapping | role |
|---|---|---|
| `one_byte` | char → code 0x00–0xDF | 1-byte codes; the code IS the glyph slot |
| `two_byte_zh` | char → its one atlas cell | the **renderA** encode table, laid out by `build/relayout_renderA.py`: ZH band (≥ 2196) = every non-mode1 / non-hanzi character, packed in code-point order; JP-band block = hanzi only mode1 sources draw. The **bank** view = its ZH-band part (`utils/text_codec.encode_tables`) |
| `jp_slot_chars` | slot 224–2195 → char | the JP ROM's own glyph at every JP-band cell, bitmap-verified (decode aid; gate `jp_band_cells` keeps unregistered cells equal to the JP ROM) |

## renderb_charset.json

`slots`: renderB 8x16 UI-font identities. Slots < 224 carry `{char, kind}` with
word-level proof; slots ≥ 224 (`kind: "ident"`) are the kanji-band identities
from the one-shot VLM contact-sheet campaign — decode aids that deliberately
never affect gate behavior (kana-leak detection keys on `kind == "kana"`).

## font/atlas12.bin

The 12×12 glyph atlas autoload payload, verbatim: 4,320 slots × 36 bytes (2 bpp,
12 rows × 3 bytes). Slots 0–2195 = original glyphs, 2196+ = added Chinese glyphs.
Copied to RAM `0x023027A0` at boot. Slot semantics in `charmap.json`. Every hanzi cell
Chinese text uses is a GameHanFont 12px raster written by
`build/regenerate_gamehanfont_atlas.py` (`font/gamehanfont_cells.json` = provenance and
hashes); non-hanzi cells (punctuation, Greek, ①…) come byte-exact from
`font/nonhanzi_cells.json` (`{char, from_slot, cell_hex}`), unregistered JP-band cells
are the JP ROM's, free ZH cells blank.  Builds compose one layer over it
(`utils/font_atlas.load_effective_atlas`): `font/latin_glyphs.json`, whose cells carry
their own old/new hash contract.

## jp/gallery.json + zh/gallery.json (→ `utils/gallery_titles.py`)

`jp/gallery.json` is extractor-owned. It pins SHA-256/size and record identities for
the six coupled mode0 resources: EV titles (`43f.bin` + `440.bin`), character library
titles (`322.bin` + `323.bin`), and unit library titles (`b38.bin` + `b39.bin`). The
metadata files carry relative offsets into their companion banks, so each pair is
rebuilt together and all owned offsets are read back after repacking. Series IDs are
assigned from exact `series_raw_hex`, never decoded text. All `*_jp` / `series.jp`
fields are best-effort decoder annotations and may improve without changing identity.
Fixed bank prefix/tail padding is extractor-recorded, asserted, and preserved verbatim.

`zh/gallery.json` deliberately contains only 54 EV translations and the 28 unique
series translations. The 274 character names and 239 unit names are joined by
`char_id`/`utid` from the canonical rosters. The gallery reader is mode0, so every
gallery string — EV titles, profile-header names and series labels — draws in the 8×12
renderB name face, byte-for-byte the encoding of the arm9 name pointers
(`utils/renderb_names.encode`, 8px per code); a roster `gallery_zh` is used only where
the full name overflows its budget. No gallery string draws a 12×12 atlas cell (gate
`surface_table_isolation`). Width gates model the actual advances
(proportional ZH-band Latin/digits/parentheses per `utils/trampoline_latin.py`,
8px native direct glyphs, 12px other high slots; series 8px per code):
104px EV, 104px series, 88px character name, 112px unit name.

## zh/stages/<_STGxx>.json (→ `utils/stage_text.py`)

Per stage file. `edits` are byte-range replacements in ORIGINAL-file coordinates
(`jp_offset` = the mapping key, pairing with `data/jp/stages/`), ascending and
non-overlapping; `inserts` are pure insertions.

```jsonc
{
 "file": "_STG05.bin", "source_size": 73388, "built_size": 76180,
 "edits": [{
   "jp_offset": "0x111e", "jp_len": 9,
   "kind": "dialogue",            // exactly one 0x15…00 00 block ("script" = other ranges)
   "zh_text": "…",                // decoded view, never enters the build
   "zh_hex": "…"                  // canonical replacement bytes
 }],
 "inserts": [{"jp_offset": "0x41c", "hex": "0000", "reason": "table_alignment"}]
}
```

`kind: "gameplay"` is no text but a repair of the original script or data tables: same length, in JP coordinates,
with `what` and `why`. `stage_text.apply_gameplay` writes these first, so a pointer in one is relocated like every
other; the gates compare a stage with the JP file after them (`run_static.stage_baseline`). They reach all editions.

`script`-kind `zh_hex` may embed absolute pointers already relocated for the final
layout — don't change lengths by hand (see `BUILD_GUIDE.md` §3). Pointer relocation and
alignment rules: `STAGE_FORMAT.md`. JP text/play order/speaker per key:
`data/jp/stages/<stage>.json`.

## zh/units.json + zh/characters.json (→ `utils/arm9_layout.py`)

The semantic name mapping, grouped per owner:

```jsonc
// units.json
{"utid": 1, "zh": "∀高达", "ptr": "0x218C0C0",
 "weapons": [{"slot": 0, "zh": "光束军刀", "ptr": "0x218E864"}]}
// characters.json
{"cid": 2, "zh": "爱娜·萨哈林", "ptr": "0x218E68F",
 "ids": [{"idn": 6, "name": {"zh": "我的战争！！", "ptr": "0x2328FA9"},
          "summary": {"zh": "手下留情", "ptr": "0x2328768"}}]}
```

* `ptr` re-aims the record's pointer word at a relocated string (bytes live in
  `zh/placements/`); absent `ptr` = the string was rewritten in place inside a
  placement pool. `zh` is the annotation mirroring those bytes (regenerate with
  the per-surface decoder — see AGENTS.md).
* `characters.json detail_offsets` re-aims slots of the 256-entry effect-detail
  offset table (`didx`-keyed).
* `units.json carrier_capacity` is a deliberate gameplay override (Eternal = 6).

## zh/ui.json (→ `utils/arm9_layout.py`)

* `labels` / `abilities` — `{zh, old_ptr, ptr, sites[]}`: every literal pointer
  word in `sites` is re-aimed from `old_ptr` (asserted against the JP image) to
  `ptr`. Keys pair with `data/jp/ui.json pointer_strings`.
* `dictionary` — the text-macro store at `0x12D770`: `offset_entries`
  (re-aimed table slots) + `string_edits` (`{offset, zh, payload_hex}` in-place
  entry rewrites; hex canonical).
* `resource_offsets` — offset words pinning rebuilt files (`1da`, `1df`), with
  `old_value` asserts.

The cut-in quote offset table is NOT data: it is derived at build time from
`zh/files/battle/cutin_quotes.json` (geometry in `utils/extract/layout.py`).

## zh/event_text.json (→ `utils/arm9_layout.py`)

The story/briefing `0x15…00 00` blocks embedded in arm9: `{offset, length, zh,
payload_hex}`, byte-length-locked. Keys pair with `data/jp/event_text.json`.
After the `0x15` each line is either inline text ending in `00`, or a pointer
line `[u32 address][0x01 pads]00` whose address (RAM `0x02121000..0x0212B3D8`,
resident pool B = `placements/briefing_blobs.json`) holds the text; the briefing
hook (cave `0x18F480`, literals at arm9 `0x18F4C4`) recognises a pointer line by
its first u32 falling in that range, for any line whose source lies in
`0x021985A4..0x021AD75E` (the whole region, the EV03 / EV40 / EV48 replay scenes
included since 2026-12-10). `utils.text_codec.iter_event_lines` splits
a payload into these lines; only inline lines are text (gate
`briefing_pointer_targets`). A pointer never contains a `00` byte, so a blob
starting at an address ending in `00` is reached through a leading `0x01` pad.

## zh/placements/ (→ `utils/arm9_layout.py`)

Encoded string storage, `{offset, text, payload_hex}` per entry (offsets are file
offsets into arm9, or bank-relative for the autoload banks):

* `battle_name_pool.json`, `idcmd_detail_pool.json`, `post_dict_labels.json`,
  `resident_caves.json` — in-place pools/caves inside the code image.
* `idcmd_detail_pool.json` and `idcmd_detail_overflow.json` (file `0x11B0A0..0x11C1FC`,
  ledger pool `retired_atlas_idcmd_details`) are generated: `build/encode_idcmd_details.py`
  packs the records of `data/zh/idcmd_details.json` (one `{didx, zh}` per effect
  detail, `{00}` line break, `{01}` blank cell; stage surface, at most 3 lines × 20
  cells) into them and writes `characters.json` `detail_offsets`.  Edit the source,
  then rerun the script.
* `retired_atlas_labels.json` — trampoline UI labels that outgrew their in-place
  slot, in the retired atlas at file `0x120F10..0x121000` (ledger pool
  `retired_atlas_labels`); a `data/zh/ui.json` label re-aims their literal sites.
  First tenant: 无ID能力, which needs 11 bytes once its ID is ZH-band Latin.
* `atlas_tail_labels.json` — UI labels with no in-place room, in the tail of the
  retired atlas after resident pool B, file `0x12B3D8..0x12D770` (ledger pool
  `retired_atlas_tail_labels`, 9,112 B; canonical band ends where the 0x12D770
  macro store begins). Same contract as `retired_atlas_labels.json`: ZH-band
  (bank) payloads, sites re-aimed by `data/zh/ui.json` labels.
* `ui_names_bank.json` (→ RAM `0x02328720`, appended autoload bank) — pool A:
  the strings `ui.json` / `units.json` `ptr` fields and the `characters.json` ID
  summary `ptr` fields aim at (132 strings, 0x6C4 B), packed from offset 0.
  `size` (word-aligned used length) may grow up to `capacity` (`0x40E0`, the span
  that survives the stage/work buffers at `0x0232C800`); the build refuses more.
  Above `0x02190000`: weapon names, summaries, UI labels only, never unit/pilot
  names. `briefing_blobs.json` is the resident pool B in the retired JP atlas
  (see `ROM_STRUCTURE.md` §2).
* `relocation_ledger.json` — the anti-double-allocation record for pool bytes
  (never hand out placement space without going through it).

## patches/

* `code_patches.json` — 36 entries `{file_offset, old_hex, new_hex, what, why}`:
  render-path detours + caves, decoder hooks, one-byte render fixes, and the seven
  free-battle gameplay threshold windows. The builder asserts `old_hex` before writing.
* `raw_regions.json` — annotated residual regions not covered by any semantic table.
  **Currently empty; keep it that way** — a nonempty file means un-understood bytes.

## zh/files/ (→ `utils/data_files.py`)

`data/zh/files/README.md` documents each of the 32 files; nine layouts:

| layout | used by | model |
|---|---|---|
| `edits` | bark banks `0/1/1dd/1de/c4f`, `1db`, `1df`, `1e0`, `1da` | runs: re-encode `zh` at `offset`, 0x00-pad to `size`; the bark banks and the four description banks lay records out through their arm9 offset tables, so an edit longer than `size` grows its record (`utils/data_files.bark_layout` / `bank_layout`, tables rewritten at build time); a description bank never outgrows its JP file size: the longest records (`bank_split`) become pool A entries (`placements/ui_names_bank.json`, `source` = `battle/<stem>.json#k`, the ledger's `effect_bank_overflow` block, packed by `build/encode_renderb_names.py --jp`) and both table copies aim there. The mode0 files (`1da` `1db` `1df` `1e0`, `b6e` `b6f`) are renderB text: `zh` in the notation of `utils/renderb_names.encode_bank`; the four description banks also commit its encoding as `zh_hex` (build input, refreshed by `build/encode_renderb_names.py --jp <JP ROM>`) |
| `caption_records` | `b6f` | one record per translated part (`index`, `zh`: renderB text, five lines each ended by `{00}{03}`, ≤10 codes per line); the file keeps its JP bytes (the 予備 spares read them), the records are pool A entries (`placements/ui_names_bank.json`, `source` = `hangar/part_captions.json#k`, packed by `build/encode_renderb_names.py`) and the build re-aims the arm9 caption table |
| `weapon_list` | `31e` | one record per JP name offset (`offset`, `zh`): the build writes the u16 index (JP's weapon-id → name mapping) and the 00-terminated names packed after it, padded to 4 bytes, plus the resource-size word |
| `cutin_groups` | `1dc` | whole-file rebuild: per record `header` + encoded `zh` + terminator `00 03 00 01` + 4-byte alignment padding; the arm9 offset table is derived from this file at build time |
| `name_records` | `b6e` | the file keeps its JP bytes; every entry (by part `index`: a `zh` name, or `jp_off`/`jp_len` for the 10 予備 spares) is a pool A entry of the ledger's `hangar_names` block (`utils/renderb_names.name_layout`, packed by `build/encode_renderb_names.py --jp`) and the build aims the arm9 name table 0x16B474 there |
| `bio_bank` | `324`, `c4b` | fixed-total-size encyclopedia banks rebuilt from encoded biographies at explicit record offsets |
| `title_version` | `c43` | the patch version in the title's lower-screen picture: `version`, `right`, `top`; `build/make_release.py` compares it with the release |
| `graphics` | `42d`, `388`, `478`, `48a`; icon sheets `37c` `385` `380` `421` `496` `474` `49f`, profile captions `43c` `443`; packed `486` `215` `216` `210` `214` `488` `4d7` `211` `212` `316`; battle words `4af` (ID cut-in effect plates, `build/generate_cutin_labels.py` from `data/zh/cutin_labels.json`) and `320` (special-defense names, `build/generate_spdef_labels.py` from `data/zh/spdef_labels.json`); italic titles `437` `444` `439` `43a` `442` `c35` `c2f` `4a5`; OBJ banks `4a1` `4a2` `217` `426` `431` `4d5`; status markers `476` | raw-tile repaints `{offset, jp_hex, zh_hex}` with original-byte asserts (tiles, not text); an optional `append_hex` is added after the original end of the file (only `210`, whose redrawn chars outgrow their block: the new block is appended and table[0] re-pointed; its loader `BtlInfo_DrawBG` reads the whole pack into the shared `g_FileBuf`, far larger). The icon-sheet tables are generated by `build/generate_icon_glyphs.py` (hand-drawn stroke masks 実→实, 単→单, 間→间 incl. the 16px 間, and the drop-shadow 場→场 of the 登場作品 captions in `43c`/`443`; 380 also takes 舰长/战斗/地图 from 388/38d), written into the existing tiles in place. `486` / `215` are packed resources: `build/generate_pack_labels.py` repaints their button labels and icons from `data/zh/pack_menu_labels.json` (12×12 atlas glyphs or hand-drawn drop-shadow masks on the reconstructed button face, plus the same icon masks), recompresses the LZSS chars into the original block (or, with `append_chars`, into a new block at the end of the file), and emits the byte difference; `216` (squad sub-menu), `210` (战斗开始) and `214` (long-range defence 散开/维持) are drawn the same way, a label may give `face_rows` (one refill index per clear row, for flat vertical-gradient button faces). The bold italic gradient titles (extras pages BGM模式/SE模式/EV回顾/人物资料/机体资料, session-clear 关卡通关 and its six captions, level-up 升级！) come from `build/generate_italic_titles.py` and `data/zh/italic_titles.json`: Noto Sans CJK SC (OFL-1.1, sha256-pinned) rendered oversampled, emboldened and sheared, mapped onto each JP row's own gradient index with anti-aliasing toward the background, JP Latin pieces (BGM/SE/EXP/！) kept, kerned on the slanted ink, centred on the JP title and repacked inside the resource's tile budget; `4a5` (胜利条件/败北条件) is an LZSS pack (`pack`: part 2 written back into its own tiles, chars recompressed in place) where only 勝/敗 are redrawn, with a per-title `font` override (`embolden`). `build/generate_obj_labels.py` and `data/zh/obj_labels.json` redraw the characters that differ in `container_0_6` OBJ banks (`utils/obj_bank.py`): per glyph the drawing (anim, cell), the clear box and the glyph source (`noto`, the 12px `atlas`, or a hand `mask` such as Fusion Pixel 8px bitmaps), styled per row from the JP drawing's own fill/outline/shadow indices and written back through the tiles that show each pixel (a pixel no tile covers, or one tile pixel needing two values, is an error; `4a2` 第三军 shares three 军 tiles with 敌军 at +16 px, so both cores are pinned and the 1/2 shadow is a coordinate checkerboard). `4a1`/`4a2` set `smooth_fill` (a one-row dark bevel is not taken as a row's fill) and `clear_strays` (JP outline/shadow pixels left alone outside the redrawn boxes are blanked). `4d5` (event pop-up 剧情EXP) has its own generator, `build/generate_event_exp_label.py`: 剧情 are the 12px atlas cells widened ×2 and stretched to 14 rows by repeating their sparsest rows (the 24px flash drawing ×2 both ways), upright, coloured per row from the JP EXP letters; its flash cells 16/19 showed tile 24 at two places, so their slot runs point the blank top-left slot at tile 0 instead (same 39-tile count, written into the cell's alignment pad). `utils/obj_bank.compose` counts tile 0 when it is not blank (`4d5` cell 0 starts there). `476` (`kind: bgres`) redraws whole status-marker labels in Fusion Pixel 8px with the block's stroke/shadow indices; the battle-prep bottom screen shows the same markers from the pack `488` (parts 10-24, drawn by `generate_pack_labels.py` with the same masks and `face_rows`, plus its 射单/近单/间 badges). `488` part 19 (分身, unchanged text) gets a one-pixel label because its corner tile 60 is shared with Bコート and the cleared ト shadow pixel must match |
| `atlas_graphics` | `3d3`–`3d7`, BackStage page chrome (`3bd` `3be` `3bf` `3a8` `42e` `433` `3b9` `3bb` `3c4` `3c5` `39d` `3f0` `3e1` `3b0` `3ca` `38f` `3b6` `3b7` `39a` `39b` `3ef` `38d` `3c6` `48e` `48f` `3eb` `3ec` `3ed`), formation badge `398` (未配属), map unit-list tags `46a`, map overview hint `42f`, terrain badge `3bc` | static BG labels rebuilt from committed 12x12 atlas cells; clear boxes and clean donor rows are explicit, and shared-tile resources are copy-on-write repacked/deduplicated within their original capacity. A label may carry its own `palette_indices` (dimmed parent breadcrumb), `shadow: null` (flat two-colour badges such as 已配属/战斗/地图), and `clear.fill: "diagonal"` (tab/button faces: erased pixels continue the face's '/' streaks instead of copying one sample column) and `clear.fill: "column"` (gradient pill faces such as `42f`: an erased pixel takes the most common non-ink value of its own column inside the clear rows). A table-level `shared_face` (`{period, copies, rows}`) restores the face of a row of identical buttons before the labels are drawn: each pixel under a JP word is read from the copies whose word leaves it visible (they must agree), and one that every word covers continues the '/' streak. `3b6` (hangar tabs) uses it: 588 of the 640 face pixels are JP pixels |
| `settings_graphics` | `3e3`, `3e4` | paired settings canvases rebuilt from semantic descriptions and focused/unfocused button styles, with fixed-capacity copy-on-write repacking |
| `name_list` | `1ea`, `b74`, `44a`, `b40` | NUL-terminated name lists rebuilt whole; `44a`/`b40` ARM9 offset tables rewritten by the build |
| `save_load_graphics` | `c34` | custom-LZSS save/load tile set plus layouts 2–21, rebuilt atomically so shared header/slot tiles cannot cross-contaminate |

## Cross-component couplings (regenerate together)

| if you change | also regenerate |
|---|---|
| `zh/files/battle/cutin_quotes.json` layout | nothing manual — the arm9 offset table + size word are build-derived |
| `zh/files/battle/ability_cards.json` append | `zh/ui.json resource_offsets` (`1da` entry) |
| `zh/files/hangar/part_names.json` | `build/encode_renderb_names.py --jp` (the pool A `hangar_names` entries) |
| any placement string layout | every `ptr` that targets it (`zh/units.json`, `zh/characters.json`, `zh/ui.json`) |
| `font/atlas12.bin` size | nothing manual — autoload list + heap floor are computed |
| `utils/extract/` behavior | `data/jp/` (rerun the dump CLI; `extraction_fresh` enforces) |
