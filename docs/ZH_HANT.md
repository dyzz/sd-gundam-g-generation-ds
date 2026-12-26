# ZH_HANT — the Traditional Chinese (Taiwan and Hong Kong) text

`data/zh-hant/` is a second, independent translation of the game into Traditional Chinese
as written in Taiwan. It follows the method Super Robot Wars Z (srwz-zh) settled for its
zh-Hant release: a parallel corpus with one entry per Simplified string. Since 2026-12-17 the story,
quotes, names, ID text and library text come from the text master (status `master`,
`build/zh_hant/import_corpus.py`, docs/TEXT_MASTER.md): edit those there. The rest was drafted by
tooling and is owned and edited here.

`build/zh_hant/build_rom.py` builds a Traditional ROM from it in a clone of the checkout
(see "Font" and "ROM" below). The normal build (`build/build.py`) does not read it.

`data/zh-hant-hk/` is the Hong Kong edition, built the same way into its own ROM (see
"Hong Kong edition" below). Every tool reads the corpus `ZH_HANT_REGION` names: `tw`
(default) or `hk`.

## Layout

```
data/zh-hant/<same path as data/zh>.json      one corpus file per Simplified file
data/zh-hant/_tables/names.json               names and terms in their Taiwan form (generated)
data/zh-hant/_tables/terms.json               Taiwan wording rules (hand-kept)
data/zh-hant/_tables/traditional_ok.json      characters s2tw converts that Taiwan text keeps
data/zh-hant/_font/charmap.json, atlas12.bin  the Traditional code table and 12x12 atlas (make_font.py)
data/zh-hant/_font/font_report.json           primary forms, handed / minted cells, aliases
data/zh-hant/_font/rom/                       the font tables of the last Traditional ROM build
```

Each corpus file holds:

```json
{"language": "zh-Hant", "region": "TW", "source": "data/zh/stages/_STG01.json",
 "entries": [{"key": "edits[jp_offset=0x1281].zh_text",
              "zh_hans_sha256": "…", "status": "draft", "text": "還剩幾架！？"}]}
```

* `key` is the path of the string in the Simplified document. `utils/zh_hant.py` defines
  it: `walk()` lists the keys and `locate()` finds a key again. List items are named by
  their identity field (`jp_offset`, `offset`, `cid`, `index`…), never by their position.
* `zh_hans_sha256` is the hash of the Simplified string this entry was made from.
* `status` is `master` (from the text master; the next import rewrites it), `draft` (tooling output,
  untouched), `edited` (changed by hand) or `reviewed`.
  Set it to `edited` when you change a text, so redrafting leaves the entry alone.
* Escapes and line breaks (`{00}·`, `{01}`, ` / `) stay exactly where the Simplified string
  has them. The audit checks this.

## Tools

| Command | What it does |
|---|---|
| `python build/zh_hant/sync.py --check` | missing / stale / orphan / bad entries; exits 1 if any |
| `python build/zh_hant/audit.py --out r.md` | review report (needs opencc) |
| `python build/zh_hant/draft.py` | drafts missing entries and stale drafts (needs opencc) |
| `python build/zh_hant/draft.py --all-drafts` | redrafts every `draft` entry after a rule change |
| `python build/zh_hant/import_corpus.py --jp JP.nds [--check]` | takes the master's strings (docs/TEXT_MASTER.md) |
| `python build/zh_hant/make_names.py [--srwz DIR] [--srw64 DIR]` | regenerates `_tables/names.json` from the sibling srwz-zh and srw64 checkouts |

`guide.json` (the in-game guide) is drafted badly by `draft.py`: it has no Japanese beside it, so the short names stay
as they are. Its entries were made with every name of the tables and of the characters file and checked by hand; give
a new or changed line the names the region's `characters.json` uses. Its characters take no atlas cell
(`build/generate_guide_glyphs.py` runs in the clone).

`draft.py` never touches `edited` or `reviewed` entries. When the Simplified text of such an
entry changes, `sync.py` reports it as stale. Follow the change by hand, then set the new
`zh_hans_sha256`.

## How a draft is made

1. A string that contains kana is copied unchanged. These are the Japanese strings the
   Simplified text also keeps.
2. Line breaks and escapes are taken out, so a word split by a break is still converted as
   one word.
3. Names from `names.json` are held:
   * a name that is the whole string is always held;
   * a full name of three characters or more is always held;
   * a shorter name or a part of a name is held only when the line's Japanese has it.
4. The rest is converted with OpenCC `s2tw` (characters only). Never use `s2twp`: its phrase
   table gives errors such as 計程車兵 and 命令列動, as Z found.
5. The `terms.json` rules are applied in order. They fix:
   * mainland wording: 高達→鋼彈, 數據→資料, 導彈→飛彈, 信息→資訊, 程序→程式, 設置→設定;
   * wrong one-to-many picks: 隻/只, 乾/幹, 髮/發, 迴歸→回歸, 后/後;
   * erhua: 這兒→這裡, 一會兒→一會;
   * names that `s2tw` breaks: 格裡普斯→格里普斯, 里克·大魔.
6. The breaks go back in. Held names are restored in their Taiwan form.

## Where the names come from

`make_names.py` matches the fork's names against the owner's finished Taiwan text:

* srwz-zh `corpus/zh-hant` entries, by Japanese hash;
* srwz glossaries and `config/zh-hant/regional-names.json`;
* srw64 `content/locales/terms/zh-Hant.json`.

It keeps only the rows whose Taiwan form is not the plain `s2tw` result, for example:

* 卡缪·维丹→卡密兒·維丹;
* 扎古→薩克;
* 基拉·大和→煌·大和;
* 浮游炮→感應砲;
* 提坦斯→迪坦斯;
* 保存→儲存 (セーブ).

The row kinds are `name`, `part` (a piece of a full name, used only when every full name
agrees) and `term`. Where the references disagree, srwz wins, as for the Simplified names
(TRANSLATION_GUIDE §2b).

## Font

The same faces as the Simplified edition:
* 12x12 text: Fusion Pixel 12px zh_hans. GameHanFont's hanzi are Fusion Pixel's;
  `make_font.py` first checks that its rasterizer reproduces all 2,288 Simplified cells.
* 8x12 names: MuzaiPixel. It covers every character the Taiwan names use.

`build/zh_hant/make_font.py --fusion … --jp …` makes the code table the way Z made its own:
1. A character the Taiwan text also uses keeps its cell (1,556).
2. A Simplified-only character hands its cell to its *primary* form: the form the corpus writes
   most often in its place, such as 发→發 and 后→後 (790 cells). So most text keeps its bytes.
3. The one-byte cells of 来 体 国 当 draw 來 體 國 當.
4. Characters still without a cell get free ZH-band cells (88): secondary forms such as 髮 裡 隻 準
   鬥 乾 幹 後, and new words such as 煌.
5. Where a primary form already had a cell of its own (着→著, 机→機), the old cell is an alias.
   The ROM build re-aims every token of an alias.

## ROM

`build/zh_hant/build_rom.py --jp … --zh-rom … --fusion … --muzai …` works in `work/zh-hant/`, a
clone of `build/`, `utils/`, `data/` and `test/`. `/work/` is git-ignored.

1. **Text.** Every corpus string goes into the clone's `data/zh`.
   * **Stage lines, event text, cut-ins, chapter cards, save titles.** Laid out anew by
     `build/text_layout.py`, as the Simplified import does, with this edition's code table and atlas.
     A stage file over the 0x13400 cap stops the build.
   * **Same length.** Any other stored payload (`zh_hex`, `payload_hex`) is patched token by token:
     each glyph token takes the cell of the Taiwan character at its place.
   * **Names.** Pilot, unit and weapon names and ID summaries are renderB strings that
     `encode_renderb_names` encodes from the annotation (`characters.json`, `units.json`),
     NUL-padded to the entry. A name of another length is used where its renderB bytes fit
     the entry. A longer one gets a new resident-cave entry and every `ptr` naming the old
     one is re-aimed. The new home is allocated byte by byte under the gates' own rules:
     * inside the bark id-map and below `0x190000` (the name-pointer band);
     * each byte either a cell's unread high half, or the low half of a JP-zero cell whose
       row no battle slot carries (`bark_map_row_liveness`);
     * inside the annotated windows of `test/golden/arm9_allowed_regions.json`
       (`code_image_parity`);
     * after a JP-zero byte, and one byte clear of every other string
       (`placement_span_safety`).

     An old entry that nothing reaches any more is dropped, so its bytes go back to the
     Japanese image's.
   * **Bios.** The importer lays them out with `build/reflow_bios.py`; one over the load buffer
     stops the build (give it a shorter text in `_tables/text_master.json`).
   * **Trampoline surfaces.** A Taiwan character that a trampoline (8px-path) surface draws
     moves into the ZH band. These strings are done first: the stage, event and title payloads are
     then laid out in the table that results, so nothing has to re-aim a token inside a script or a
     pointer line.
   * **Text the build encodes** (`ENCODED_AT_BUILD`: barks, battle and hangar texts, weapon
     names, ID-command names and details, system text): taken at any length.
   * **Cheat page labels** (`atlas_tail_labels.json` rows with `cheat_page`). Only the cheat
     cave's address table names them: one that does not fit moves past the pool's last entry
     and the table's word is re-aimed (`cheat_label`). The other rows of the name pools
     (`DERIVED_POOLS`) are refilled from the records that point at them.
   * **Everything else.** A string the steps above refuse keeps the Simplified bytes; the build
     prints `KEPT in the Simplified wording: …` for each. There is none today in either region.
2. **Pass 1.** Install the `make_font` table and run the fork's own encoders:
   `encode_idcmd_details`, `generate_idname_glyphs` (MuzaiPixel) and `encode_renderb_names`.
   Then build.
3. **Pass 2.** Run `relayout_renderA` on the pass-1 ROM. It sets bands by surface, packs the
   table and re-aims every payload. Then redraw the atlas (`fusion_atlas.py`, Fusion Pixel in
   place of GameHanFont), build the Latin layer and the encoders, and build.
4. **Re-scan.** Re-scan the renderB name slots on the result until the table holds.

The clone drops or re-pins the Simplified build's pinned output facts:
* the tile counts and hashes of the three image-text menus that draw text from the atlas
  (battle system, map command, settings);
* the exact size of the special TEAM pool. The Traditional pool is 1,676 B, against
  1,684 B for Simplified.

When a build-time bank changes size, its exact ledger reservation follows that size.

Owner 2026-12-11: keep the short forms the Simplified edition sized its rows for:
PLANT (not P.L.A.N.T.) and 機砲 (not 機關加農砲). `make_names.py` applies this, as `SHORT`.
Z's spirit-command rows (集中→專注 …) are not used: the game has no spirit commands, and the
row rewrote the ordinary word 集中.

Last build (2026-12-12):
* boot smoke passes 5/5, and the dialogue grind (150 presses through the first stage)
  does not freeze;
* static gates (run in the clone) pass 70/75;
* `payload_text_consistency`, `bio_line_geometry` and `special_team_dialogue` pass;
* every stage dialogue line carries its Taiwan text; 466 records were re-encoded, and the
  stage files grew 136 B over the Simplified edition;
* 39 name records moved to new homes, 52 fit their entry;
* 96 strings still showed their Simplified cell forms (briefing and event text, barks,
  cut-in quotes, a few weapon names and captions).

Build of 2026-12-16: no string keeps the Simplified wording; 12 briefing strings moved, 13 fit
in place; 470 dialogue records re-encoded (+144 B); static gates 74/80.

Build of 2026-12-17, text from the master: no string keeps the Simplified wording, 45 names moved,
static gates 75/80, boot smoke 5/5, stage start 6 of 7 (`_STG98` is not reached by the harness in any
edition).

Since 2026-12-21 the gates run with `--edition tw` / `--edition hk` (`build/build_editions.py`
passes it) and every gate that runs passes. The clone's `data/zh` and `data/charmap.json` hold the
edition's text and code table, so the checks of the repository's own Simplified data tree skip
there; the zh run of the same commit makes them:
* `unit_tests` (they test the data tree), `extraction_fresh` (the extractor decodes the JP dump with
  `data/charmap.json`; in the clone the one-byte 來 renames the dump's 来), `term_sweeps` (the
  rulings are the Simplified wording; the Traditional names and terms come from their own tables);
* `profile_index` checks only the ARM9 count tables: the Traditional editions sort by the
  Simplified pinyin keys (by record id), so their names are not the key names;
* `translation_coverage` has a floor per edition (`test/golden/coverage_baseline.{tw,hk}.json`):
  whether an untouched JP DICT_TEXT entry counts as kana depends on the cells an edition
  registers (Hong Kong leaves cell 1955 as the JP ぽ, Simplified / Taiwan draw 连 / 那 there);
* `bank_onebyte_regression` no longer scans the ID-command detail pool in any edition: it is mode1
  text (`utils/capacity.MODE1_ONLY`), where a one-byte code is an atlas cell (the Traditional
  pool uses the one-byte cells of 開 間 機 …).

Pass 2 also redraws the image text, all with `--edition zh-hant`:

* the packed buttons (`generate_pack_labels.py`: 出擊, 全機射擊, 攻擊開始 ...), the ID cut-in plates
  (`generate_cutin_labels.py`) and the special-defense names (`generate_spdef_labels.py`). A button
  with `keep_jp` (待機, 決定, 戦闘開始) keeps the JP drawing; the last two tables carry their own
  Traditional words, the same for Taiwan and Hong Kong;
* icons (`generate_icon_glyphs.py`): 實, 單, and 萬 for the 万 badge. 間, 場 and the 艦長 badge are
  the JP drawing, and 380's badges come from the clone's 38d (戰鬥 / 地圖);
* banners, pop-ups and titles (`generate_obj_labels.py`, `generate_sprite_labels.py`,
  `generate_event_exp_label.py`, `generate_italic_titles.py`): 我軍, 爆擊!!, 等級提升,
  遊戲結束, 章節完成, 劇情EXP, 關卡通關 and the rest;
* characters whose JP form the Simplified edition can keep but this one cannot: 勝利條件 / 敗北條件
  (4a5), 裝甲 (476, 488), 英數 / 記號 (43a) and the 萬 of the terrain legend (48a); the last two are
  `build/zh_hant/make_jp_forms.py`.

`data/zh-hant/_drawings/image_text.json` says what these editions draw differently from the
Simplified specs (`utils/edition.py`): the JP drawing where it already is the Traditional form
(獲, 開, 軍, 敵, 復, 減, 細胞 ...), otherwise the clone's own atlas cell, or a committed mask. The masks
come from Fusion Pixel 8px and Noto Sans CJK SC through `build/zh_hant/draw_image_masks.py`; run it
again only when a word or a drawing changes. A build needs no extra font.

Not changed: the 8 px 弾 ammo icon, whose body is too small to show 彈, and every banner with 撃:
撃破!! (426, copied in 424 and c2c), 先制攻撃 (44f) and 攻撃開始 (4a2). At these sizes 擊 only clogs,
and a glyph from another font stands out beside the JP ones (owner ruling 2026-12-16). In 4a2 only
自 → 我 is drawn.

The title and bonus menu buttons (42d) are Traditional too: `build/zh_hant/make_title_menu.py`
draws every word from the final atlas onto the JP frames with the English builder's
`title_menu.draw`. Its tile copies make the file 24,580 bytes (JP 20,332), and the build registers
the new length in `g_FileSizes` (`utils/rom.store_file_sizes`); with the old length the next file
loaded overwrites the palettes. The Simplified table is drawn by the same script
(`--simplified`, run in the repository; EV / START come from `data/font/title_menu_parts.json`).

The in-combat force table (478) shows 戰艦 / 我軍 / 友軍 / 敵軍: pass 2 runs
`build/zh_hant/make_force_hud.py` once the atlas is final. It redraws the Simplified glyphs
from the clone's own atlas cells at the same places and re-encodes the file into its 55 tiles.
The ROM build then warns that 478's hash differs from the Simplified manifest, as it does for
the other redrawn files.

## Hong Kong edition

`data/zh-hant-hk/` has the same layout as `data/zh-hant/` (region `HK`) and its own ROM. It has no
master of its own. Since 2026-12-17 its story, quotes, names, ID text and library text are the
master's Taiwan text turned into Hong Kong's by `build/zh_hant/hong_kong.py`: edit the text in the
master, the names and wording in the tables below. The other strings (menus, the battle effect
banks, labels) are drafted from the Simplified as Taiwan's are, and owned here.

```
export ZH_HANT_REGION=hk
python build/zh_hant/hong_kong.py         # _tables/from_taiwan.json (Taiwan -> Hong Kong)
python build/zh_hant/make_terms_hk.py     # _tables/terms.json (HK wording of the drafts)
python build/zh_hant/make_names.py        # _tables/names.json (HK names of the drafts)
python build/zh_hant/draft.py --prune
python build/zh_hant/import_corpus.py --jp JP.nds
python build/zh_hant/make_font.py --fusion … --jp JP.nds
python build/zh_hant/build_rom.py --jp … --zh-rom … --fusion … --muzai …
```

The Taiwan corpus must be imported first: `hong_kong.py` keeps only the names it uses.

Output: `sd-gundam-g-generation-zh-hant-hk.nds`; the clone is `work/zh-hant-hk/`.

* **Names.** Super Robot Wars Z's Hong Kong release first (srwz-zh `corpus/zh-hant-hk`,
  `glossary-zh-hant-hk`, the `hk.to` column of `config/zh-hant/regional-names.json`), then
  Marchwind 64's `content/locales/terms/zh-Hant-HK.json`. Examples: 夏亞·阿茲納布爾→馬沙·亞斯洛布,
  阿姆羅→阿寶, 吉翁→自護, 薩克→渣古, 迪坦斯→泰坦斯, 鋼彈→高達. The short forms PLANT and 機砲
  hold here too.
* **When a name is taken.** A name of three characters or more always; a shorter one only where the
  line's Japanese has it, or when it is in `ALWAYS` (no other word of this game holds it). `OTHERS`
  are names that contain one of those and must stay, `SKIP` are table rows that are not a pair in
  this game, `HAND` are settled by hand.
* **Wording.** Z's `regional-terms.json` (`tw` → `hk`) and `OWN`: 妳→你, 身分→身份,
  機器人→機械人. `make_terms_hk.py` derives the rules of the drafted strings from the Taiwan rules
  and the same table; rows Z marks as sense-dependent go to `review_senses`.
* **Characters.** `_tables/hk_characters.json` is Z's 27-pair HK character map (衛→衞, 裡→裏,
  著→着 …), with its `left_out` list (群 stays 群). It is applied last.

A draft of the Hong Kong edition does not see a new Taiwan wording of a string the master lacks:
change such a string in both corpora.

Build of 2026-12-17: 43,501 of the entries come from the master. Static gates 76/81 at the time
(see "ROM": the gates now run per edition and pass). `_STG21A` and `_STG98` fit their cap with the one-byte codes.

`translation_coverage` counts bytes as kana from any 0x15 to the next `00 00`. Once a
file has grown, a relocated pointer can read `0x0233_15xx` and send that scan into
bytecode, so the count can move by a thousand with no text change (`_STG13A` once grew 8 B
and "gained" 1,212 kana). Compare the kana bytes of the dialogue records themselves before
reading a drop there as untranslated text.

## Review

`audit.py` lists:

* **simplified**: a character `s2tw` would convert that the owner's Taiwan text never uses;
* **structure**: escapes or breaks that differ from the Simplified string;
* **names**: a known name left in its plain conversion where the Japanese has it;
* **confusions**: known wrong picks (幹涉, 恢複, 髮射…);
* **review**: every occurrence of a `terms.json` review word (保存, 項目, 設置, 回覆), which
  depends on the sense.

These need a decision by eye:

* 炮/砲: both corpora write 砲 everywhere (`terms.json`; `test/test_zh_hant_corpora.py`).
* Names where the Simplified record has no Japanese beside it (barks, cut-in quotes, ID names and
  details, conditions, stage titles, gallery, captions, the cheat page): the draft could not see
  them and left the plain conversion. They were set by hand on 2026-12-16; give a new string of
  these surfaces the region's name yourself.
* 回覆: every 回覆 in this game is the HP and EN recovery sense, so drafts write 回復; Taiwan 回覆 means "reply".
