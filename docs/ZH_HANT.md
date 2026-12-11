# ZH_HANT — the Traditional Chinese (Taiwan) text

`data/zh-hant/` is a second, independent translation of the game into Traditional Chinese
as written in Taiwan. It follows the method Super Robot Wars Z (srwz-zh) settled for its
zh-Hant release: a parallel corpus with one entry per Simplified string, drafted once by
tooling, then owned and edited by hand.

The ROM build does not read it yet. Fonts, the charmap and image text for a Traditional ROM
are a later step.

## Layout

```
data/zh-hant/<same path as data/zh>.json      one corpus file per Simplified file
data/zh-hant/_tables/names.json               names and terms in their Taiwan form (generated)
data/zh-hant/_tables/terms.json               Taiwan wording rules (hand-kept)
data/zh-hant/_tables/traditional_ok.json      characters s2tw converts that Taiwan text keeps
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
* 暴擊 is kept from the Simplified text.
