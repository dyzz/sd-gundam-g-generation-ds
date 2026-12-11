# ZH_HANT — the Traditional Chinese (Taiwan) text

`data/zh-hant/` is a second, independent translation of the game into Traditional Chinese
as written in Taiwan. It follows the method Super Robot Wars Z (srwz-zh) settled for its
zh-Hant release: a parallel corpus with one entry per Simplified string, drafted once by
tooling, then owned and edited by hand.

`build/zh_hant/build_rom.py` builds a Traditional ROM from it in a clone of the checkout
(see "Font" and "ROM" below). The normal build (`build/build.py`) does not read it.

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
* `status` is `draft` (tooling output, untouched), `edited` (changed by hand) or `reviewed`.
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
| `python build/zh_hant/make_names.py [--srwz DIR] [--srw64 DIR]` | regenerates `_tables/names.json` from the sibling srwz-zh and srw64 checkouts |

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
   * **Same length.** A stored payload (`zh_hex`, `payload_hex`) is patched token by token:
     each glyph token takes the cell of the Taiwan character at its place.
   * **Stage dialogue.** A fixed-size record: unchanged characters keep the fork's tokens and
     only the changed run is encoded anew. The record is padded with `{00}` to its old length
     (at least the two that end it). A row over 18 codes gets its breaks back where the
     Simplified line had them, or is refilled.
   * **Pool-B briefing strings.** A shorter string is re-encoded the same way and NUL-padded
     in place, unless a pointer lands inside it. An event_text record whose lines all point
     at those strings is annotated with what they hold.
   * **Bios.** They are laid out anew with `build/reflow_bios.py`'s `layout`, within the
     load buffer.
   * **Trampoline surfaces.** A Taiwan character that a trampoline (8px-path) surface draws
     moves into the ZH band.
   * **Everything else.** A longer string, or one the steps above refuse, keeps the
     Simplified bytes and shows their cell forms (handed cells draw their primary form).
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

Last build (2026-12-11):
* boot smoke passes 5/5;
* static gates (run in the clone) pass 70/75;
* `payload_text_consistency`, `bio_line_geometry` and `special_team_dialogue` pass;
* about 360 strings still show their Simplified cell forms, because their Taiwan text is
  longer than the bytes allow.

The five failures are gates written for the Simplified edition:
* `untranslated_dialogue`: its allowlist names the staff-credit blocks by their Simplified
  text;
* `term_sweeps`: the Simplified term sweep list;
* `extraction_fresh`: the one-byte 來 renames the JP dump's 来;
* `bank_onebyte_regression`: the ID-command detail pool now uses the one-byte cells of
  開 間 機 …, as the Simplified edition does for 上 下 中;
* `unit_tests`.

Image text (title menu, BackStage tiles, italic titles) is still the Simplified drawing.

## Review

`audit.py` lists:

* **simplified**: a character `s2tw` would convert that the owner's Taiwan text never uses;
* **structure**: escapes or breaks that differ from the Simplified string;
* **names**: a known name left in its plain conversion where the Japanese has it;
* **confusions**: known wrong picks (幹涉, 恢複, 髮射…);
* **review**: every occurrence of a `terms.json` review word (保存, 項目, 設置, 回覆), which
  depends on the sense.

These need a decision by eye:

* 炮/砲: Z writes 砲 in most names but keeps 炮 in some, such as 雷射炮.
* 回覆: every 回覆 in this game is the HP and EN recovery sense, so drafts write 回復; Taiwan 回覆 means "reply".
