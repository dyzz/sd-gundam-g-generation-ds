# TEXT_MASTER — one source for the translated text

The story, name, quote and library text is translated once, in sdgundam-recomp
`content/locales/<locale>/` (the *master*). The NDS editions are to take their text from there and
keep only what is theirs: layout, glyphs, image text, menus, and short forms for what does not fit.

| Edition | Master locale | State |
|---|---|---|
| Simplified (`data/zh`) | `zh-Hans` | imported by `build/import_zh.py` (2026-12-17) |
| Taiwan (`data/zh-hant`) | `zh-Hant` | imported by `build/zh_hant/import_corpus.py` (2026-12-17) |
| Hong Kong (`data/zh-hant-hk`) | `zh-Hant` | the Taiwan text in its Hong Kong form, by the same importer (2026-12-17) |
| English (`data/en`) | `en` | imported by `build/en/import_recomp.py` (2026-12-17) |

Edit a string the master holds in the master, then import it into every edition that takes it. What
the master lacks (menus, the battle effect banks, terrain, image text) is edited under `data/`.

## Importing the Simplified text

```
python build/import_zh.py --jp JP.nds [--recomp ../sdgundam-recomp] [--check]
```

It writes stage lines, briefings and event lines, barks, cut-ins, bios, names, ID text and stage
titles into `data/zh`, and registers the new characters in the charmap. `--check` writes nothing and
exits 1 when `data/zh` differs from the master. A second run changes nothing.

After an import that changed text:

1. `build/regenerate_gamehanfont_atlas.py --fusion … --jp JP.nds`, `build/generate_latin_glyphs.py
   --jp JP.nds`, the regenerator again; `build/generate_idname_glyphs.py` when a name has a new
   character; `build/encode_idcmd_details.py`; `build/encode_renderb_names.py --jp JP.nds`.
2. Build, then `build/relayout_renderA.py BUILT.nds --jp JP.nds`, and step 1 once more.
3. `build/refresh_manifest.py`, build, and the checks AGENTS.md lists.

How the text fits:

* Rows keep the master's breaks when they fit 18 codes; otherwise `text_master.wrap` breaks the line
  again, keeping names and Latin words whole.
* A staff credits block keeps its rows; `text_master.credit_columns` puts its columns in line for the
  translated names, and the build writes its width so that the script centres it
  (`stage_text.talk_origin_edits`).
* A stage file over the 0x13400 cap drops the padding of its records first, then uses the one-byte
  codes whose cell is identical. If it is still over, shorten the line in the master.
* Briefing and event lines are laid out again in pool B, the chapter titles in their fragment of the
  briefing bank, the save-list titles in the `atlas_tail_labels` pool.
* Where the master differs only by the blank after ！ or ？, or by an ID name's blanks and dots, the
  NDS spelling stays.

`data/text_master.json` holds the master commit of the last import and the overrides: the few strings
the NDS words differently, each with its reason and the hash of the master text it replaces. When the
master changes such a string the importer reports it. The file is outside `data/zh` because every
JSON there is scanned as game text.

## Importing the Taiwan text

After the Simplified import:

```
python build/zh_hant/draft.py --prune           # an entry per Simplified string (needs opencc)
python build/zh_hant/import_corpus.py --jp JP.nds [--recomp ../sdgundam-recomp] [--check]
python build/zh_hant/sync.py --check
python build/zh_hant/make_font.py …  then  build/zh_hant/build_rom.py …     (docs/ZH_HANT.md)
```

The importer is the Simplified one with another master and another target: it writes the corpus
entries, with status `master`, breaks the rows the same way and keeps the {01} blanks after ！ and ？.
43,501 of the 47,628 entries come from the master. `data/zh-hant/_tables/text_master.json` holds the
master commit and the overrides: six bios over the load buffer, two title cards and four lines of EV03.

Both editions lay out their payloads with `build/text_layout.py`: stage records, event lines, chapter
cards, save titles and cut-ins are encoded from the text, never patched from older bytes. The Taiwan
text of `_STG21A` and `_STG98` fits the 0x13400 cap only with the one-byte codes.

## Deriving the Hong Kong text

`ZH_HANT_REGION=hk python build/zh_hant/import_corpus.py` writes the Hong Kong corpus from the same
master: each Taiwan string goes through `build/zh_hant/hong_kong.py` (names, then wording, then
character forms), and so do the Taiwan overrides. The tables and the tool order are in
docs/ZH_HANT.md, "Hong Kong edition".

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

Any change to the English text moves the cell allocation. The English build therefore reserves the
cells of every ID-command name that 15 codes can show whole (docs/EN.md, "ID-command names").
