# TEXT_MASTER — one source for the translated text

The story, name, quote and library text is translated once, in sdgundam-recomp
`content/locales/<locale>/` (the *master*). The NDS editions are to take their text from there and
keep only what is theirs: layout, glyphs, image text, menus, and short forms for what does not fit.

| Edition | Master locale | State |
|---|---|---|
| Simplified (`data/zh`) | `zh-Hans` | compared, not imported yet |
| Taiwan (`data/zh-hant`) | `zh-Hant` | compared, not imported yet (still drafted from the Simplified) |
| Hong Kong (`data/zh-hant-hk`) | none | to be derived from the Taiwan master |
| English (`data/en`) | `en` | stages, names, ID text and cut-ins imported by `build/en/import_recomp.py` |

Until an edition is imported, edit its text under `data/` as before.

## The comparison report

```
python build/import_master.py --jp JP.nds [--recomp ../sdgundam-recomp] [zh-Hans] [zh-Hant] [en]
```

It changes nothing under `data/`. `work/master/<edition>/report.md` holds the counts per surface, the
lines that do not fit their box, the characters without an atlas cell, the stage files that would
pass the 0x13400 cap, and samples. `<surface>.tsv` beside it lists every string that is not the
master's, one row per distinct text:

* `same`: the master's text in NDS notation (`text_master.to_nds`: 、 for ，, 「」 for “”);
* `layout`: the same wording, other punctuation or row breaks;
* `changed`: another wording;
* `absent`: the master has no row for this Japanese.

The fit counts are exact for the boxes; the stage sizes are estimates. A library record's byte
limit and the briefing pool are not checked here (`build/reflow_bios.py`, `utils/capacity.py`).
The 155 spare character records (欠番) are left out: their names belong to the NDS.

## Keys

The master holds no Japanese: a row is keyed by a SHA-256 (`utils/text_master.py`).

* Stage lines: the offset of the line's 0x15 and the hash of its raw bytes, without the 0x15 and
  the closing 00. In a mixed block the line starts after the commands (`utils/stage_lines.py`). A
  line the master lacks at that offset takes the text of the same Japanese elsewhere, when all
  copies agree.
* Everything else: the hash of the decoded Japanese of `data/jp`.
* Battle quotes: one row per page, hashed over the recomp's own decoding, which names 167 atlas
  slots differently. `data/extraction/recomp_quote_glyphs.json` holds those names, for keys only.

The files are plain TSV: a quotation mark is a character, never CSV quoting. An import that read
them as CSV left `"This ""Rival Route""\nends here."` in 684 English stage records (v2.1; fixed by
re-importing, `test/test_text_master.py` checks the corpus).

Any change to the English text moves the cell allocation, so recheck the truncated ID-command names
after an import (`id_names` in `layout.json`): the re-import above cut "This isn't a kids' game!" to
"This isn't a kids'" at 15 codes, which v2.1 showed whole.
