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
  * `recomp:work`: sdgundam-recomp `local/i18n/work/stages`;
  * `recomp:content`: sdgundam-recomp `content/locales/en/stages`;
  * `same-jp`: copied from another block with the same Japanese bytes (the route-end messages
    repeat in every stage);
  * `recomp:cid` / `recomp:ja`: recomp `work/names.tsv`, matched by cid or by Japanese name.
* Line breaks (`\n`) only mirror the Japanese and are ignored, because the build refills every
  line. `{01}` (the Japanese full-width blank) reads as a space.
* A name entry may carry `"short"`: the form the 80 px speaker plate shows. Without it, the
  build shortens a name that does not fit, rule by rule (`utils/en_text.PLATE_RULES`):
  Federation→Fed., Senior→Sr., (ZERO System)→(ZERO), and so on. Shortening stops at the
  first form that fits. `work/en/summary.json` lists every shortened name.

| Command | What it does |
|---|---|
| `python build/en/import_recomp.py --jp JP.nds [--recomp DIR]` | drafts `todo`/`draft` entries from sdgundam-recomp |
| `python build/en/import_recomp.py --jp JP.nds --check` | writes nothing; exits 1 if a hand-edited entry is stale or orphaned |

Import of 2026-12-12: 26,339 dialogue lines, 350 of them `todo`. Most of those are developer
test strings (`あいうえお…`) and STG98; about 150 are real lines the recomp table lacks. All
562 names are drafted.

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
* `MsgWin_DrawText` row clamp 18 → 32 codes at 0x2BD76, 0x2BD7A, 0x2BDA2 and 0x2BDA6.
  `TextWork.codes[0x21]` holds 33. `Text_BlitGlyphRow` does not clip, so the build checks
  every row's width.
* `Talk_Open`'s "show the whole page" count 0x24 → 0x40 at 0x2BB96, 0x2BBD0 and 0x2BBFA.
  The battle paths (`bsc_C.c`, `rules_B.c`) still use 0x24.

## Dialogue layout

`paginate` fills each block anew.

**Rows and pages:**
* A row is at most 216 px (the 27-tile box) and at most 32 codes.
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
and the rest of the file is large. A stage whose English overruns the cap keeps all of its
dialogue in Simplified, and the build runs again without it. Its Simplified bytes then decide
which one-byte codes are free. `summary.json` lists such stages under `held_zh_stages`,
with each one's overrun and its longest blocks.

On 2026-12-12 two stages do not fit:

| stage | English size | over the cap | note |
|---|---|---|---|
| `_STG21A` | 80,387 B | 1,539 B | still about 800 B over with unlimited two-byte cells |
| `_STG98` | 80,249 B | 1,401 B | about 450 B over with unlimited two-byte cells; this is the reachable story-all-clear dialogue |

Every stage carries the same route-end message (about 1.1 KB in English).

Ways to close the gap:
* trim the longest lines of these stages in the corpus (as `edited` entries);
* JP-band slots for font1-only cells, with a second table for them;
* new `DICT_TEXT` macros, which first needs proof of which entries are dead, because
  `Text_Printf %C` pushes codes from code.

## Names

* **Plate limits.** The speaker plate is `Text_SetString(…, 0xA)` on font0 over 10 tiles,
  so a name may be at most 80 px and at most 10 codes.
* **No sharing with the Simplified bytes.** A Simplified name's bytes may be shared with
  other strings, so English names are never written over a string another pointer reaches
  into.
* **Where names go.** Every distinct plate string is placed best-fit, longest first:
  1. into the Simplified name strings that only char-DB pointers reach. The unused rest of
     each is zeroed;
  2. then into the free tails of `retired_atlas_tail_labels` (after the advance table),
     `idcmd_detail_overflow` and the ID-name bank.

  All of these lie below `0x02190000`, the band limit `name_pointer_band` enforces.
* **Dummy records.** JP dummy records with junk pointers are left alone.

## Gates

`build/en/check_rom.py` reads everything back from the built ROM:

| gate | checks |
|---|---|
| `en_patches` | the advance BLs, row clamps and show-all counts are in place |
| `en_free_slots` | every English ZH-band slot was `zh_empty` in the Simplified ROM, and every one-byte code is free (re-scanned) |
| `en_atlas_cells` | each English slot draws its cell, and its table byte is the cell's width |
| `en_dialogue_rows` | every laid-out block is in its stage file; every row ≤ 216 px (by the ROM's own table) and ≤ 32 codes; ≤ 2 rows a page |
| `en_choices` | option count equals the JP's, each in `0C … 0D`, each ≤ 192 px |
| `en_names` | each translated char-DB pointer < 0x02190000 and decodes to its plate string, two-byte cells only, ≤ 80 px, ≤ 10 codes |
| `en_stage_cap` | every stage file ≤ 0x13400 |

## Last build (2026-12-12)

Base: the Simplified ROM from fork `98f7d66`.

**Dialogue:**
* 99 of 101 stages are English;
* 24,862 of 26,339 dialogue lines in 25,019 pages, 165 blocks split;
* the 8 choices keep their option count;
* 233 lines are `todo` and keep their Simplified bytes;
* `_STG21A` and `_STG98` are held in Simplified.

**Cells:** 129 one-byte and 839 two-byte; 754 multi-letter cells allowed.

**Names:** 562 names as 285 strings. They went into Simplified name bytes (199), the atlas
tail (54) and the ID-detail tail (32).

**Checks:**
* all 7 gates pass;
* mds-runner new game: the STG00 opening, 70 pages through the choice and the first battle,
  draws English with the one-byte cells, choice brackets and English plates.

## Build

```
python build/build.py ...                       # the Simplified ROM first
python build/en/import_recomp.py --jp JP.nds    # only when the recomp text changed
python build/en/build_rom.py --jp JP.nds --zh-rom sd-gundam-g-generation-zh.nds --muzai MZPXorig.ttf
python build/en/check_rom.py --rom sd-gundam-g-generation-en.nds --jp JP.nds \
    --zh-rom sd-gundam-g-generation-zh.nds --muzai MZPXorig.ttf
```

`work/en/summary.json` holds the counts, the shortened names and the patch log.
`work/en/layout.json` holds every block's pages, the slot map and the plates.

## Not yet English

* event text and briefings;
* battle barks and cut-ins;
* bios;
* unit, weapon and ID names;
* every menu.

Each of these needs its own pass, because each surface has its own width.

Choices still show the JP `『』` brackets, because 0x0C and 0x0D are shared JP cells.

The pilot name also appears outside the plate (rosters, the status panel). Those screens are
at least as wide as the plate (the Simplified names reach about 84 px there), but each needs
a look in the emulator.
