# Battle bark drafting guide (SD Gundam G Generation DS, English patch)

The 2026-12-12 drafts of `data/en/barks.json` were written under these rules. Each batch was a
JSON list of segments and was checked for ids, `{W}` count, ASCII and length. Use the same
rules when revising.

You translate short battle voice lines ("barks") that pilots shout during combat
animations: attacking, getting hit, dodging, being shot down, supporting a teammate,
and so on. Each item in your batch file has:

- `id`: copy it into your output unchanged
- `jp`: the Japanese line. ` / ` is a row break and ` // ` a page break in the original
  box. They only show the original pacing: your English is re-wrapped automatically, so
  write it as plain sentences. **Never output " / " or " // ".**
- `zh`: the Simplified Chinese patch's translation, as a reference for meaning. It is
  sometimes loose; the Japanese wins.
- `speakers`: the English name (with the Japanese) of who says it, most frequent first.
  Use it for the voice: Amuro is not Domon, Relena is not Gato.
- `where`: file#record. For 0.bin, `lineN` is the situation slot (0–22) of that pilot's
  line set. Lines with the same N across pilots share a situation, so they are useful as context.

## Output

Write one JSON object to the path you are given, mapping every `id` (as a string) to the
English line. Every id in the batch must be present, with a non-empty string.

## Style

- Natural, punchy English, as in a good anime dub or fansub of Gundam. Short and
  speakable. Keep each character's register: polite, rough, arrogant, childish, military.
- Keep the emotional punctuation of the Japanese:
  - `……` becomes `...`
  - `！！` becomes `!!`
  - `！？` becomes `?!`, as in the dialogue
  - a stutter becomes `I-I...`
  - a drawn-out yell may become `Take thiiis!`
- Use ASCII only:
  - straight quotes `'` and `"`
  - `...` for an ellipsis; never the `…` character, an em dash or `～`
  - `-` for a dash
- Names and terms come from the glossary (`glossary.tsv`, ja→en; grep it). Common forms:
  - people: Amuro, Char, Kamille, Judau, Domon, Heero, Kira, Athrun
  - factions and terms: Zeon, the Federation, Newtype, Mobile Suit
  - Keep honorific-free English. 「〜さん」 becomes the bare name, or "Mr./Ms." where it is
    clearly formal. 「大佐」 becomes "Captain" for Char.
- `{W}` is the name of the weapon being fired, inserted at runtime, e.g. "Beam Rifle". Keep
  exactly as many `{W}` as the Japanese has and use it naturally: 「{W}！」 becomes "{W}!",
  and 「{W}、いけぇ！」 becomes "{W}, go!".
- `{01}` is a blank cell. Drop it.
- Placeholder or debug lines such as 「チーム攻撃 固定応答セリフ05」 get a literal English
  rendering, e.g. "Team attack fixed reply 05".
- The same Japanese line from different pilots is one item: choose wording that suits the
  listed speakers.

## Length

The game shows 2 rows of about 40 characters a page; long lines take more pages and slow
the battle down.
- Aim for no more than about 1.3× the meaning. Most lines should be under 60 characters.
- Hard maximum: 110 characters.
- Items whose `files` contain `c4f.bin`: hard maximum 45 characters.

## Examples (from the existing English recomp, same style)

The recomp's own battle quotes (`origin: recomp:battle-quotes` in barks.json).

## Check before you finish

Every id present; `{W}` count as in the Japanese; ASCII only; length caps above.
