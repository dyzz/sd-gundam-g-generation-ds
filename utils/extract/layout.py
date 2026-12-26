"""Canonical ROM layout: every table address / record geometry of the JP game.

This module is THE single home for reverse-engineered layout knowledge used by
extraction (`utils/extract/`), the dump CLI (`build/extract_data_from_game.py`)
and the review guide (`build/build_guide.py`).  The static gates in
`test/run_static.py` keep their own independent copies BY DESIGN (a gate must
not trust the build's inputs), and `utils/arm9_layout.py` keeps the write-side
constants it asserts against the image; everything else imports from here.

All offsets are arm9 FILE offsets unless the name says RAM.  Provenance for
each table is docs/ROM_STRUCTURE.md + the disassembly evidence cited inline.
"""
from __future__ import annotations

RAM_BASE = 0x02000000
ARM9_HEAD_END = 0x1B6DB8         # end of the ORIGINAL JP image (resident band)

# ---------------------------------------------------------------------------
# glyph banks / autoload
# ---------------------------------------------------------------------------
JP_ATLAS_OFF = 0x11A2A0          # JP in-image 12x12 atlas (2196 slots)
JP_ATLAS_SLOTS = 2196
RENDERB_OFF = 0x133F14           # 8x16 UI font (renderB); spans to the system
                                 # dict: (0x1444B4-0x133F14)/32 = 2093 glyphs
GLYPH_CELL = 36                  # 12x12 2bpp atlas cell bytes
RENDERB_CELL = 32                # 8x16 2bpp renderB cell bytes
ZH_ATLAS_RAM = 0x023027A0        # appended atlas RAM base in the ZH build
ZH_BRIEF_RAM = 0x02121000        # retired resident JP atlas, after EV/TEAM caves
ZH_BRIEF_SIZE = 0xA3D8           # briefing/help + chapter-title fragment
BATTLE_CODE_RAM = 0x0232A1E4     # START skip and repairs (data/patches/qol/battle.c): a hole in pool A's UI string bank,
BATTLE_CODE_END = 0x0232A5E4     # behind the ledger's effect_bank_overflow block
CAPTURE_CODE_RAM = 0x0232A980    # capture reasons (data/patches/qol/capture.c): pool A, between the UI string bank, which
CAPTURE_CODE_END = 0x0232AD00    # grows up to CAPTURE_CODE_RAM, and the save slots' screen part
SAVE_UI_RAM = 0x0232AD00         # nine save slots, screen part (data/patches/qol/saveslots.c): pool A, below the
SAVE_UI_END = 0x0232B000         # speaker-plate table
PLATE_MAP_RAM = 0x0232B000       # speaker-plate name table (utils/speaker_plate.py): pool A, above the UI
PLATE_MAP_END = 0x0232B600       # string bank, which grows below it
LOG_CODE_RAM = 0x0232B600        # dialogue log code (data/patches/qol/chatlog.c): pool A above the plate table,
LOG_CODE_END = 0x0232C000        # in the same boot autoload copy
GUIDE_CODE_RAM = 0x0232C000      # the in-game guide's resident part (data/patches/qol/guide.c): the same copy, below the
GUIDE_CODE_END = 0x0232C400      # log state
LOG_STATE_RAM = 0x0232C400       # dialogue log state: top of pool A, never loaded, cleared or written by the game
LOG_STATE_END = 0x0232C800       # == STG_BASE
# the guide's buffers while its page is open: work memory that battles, the hangar and the map's own windows load
# anew when they open (guide.bin, utils/guide.py)
GUIDE_WORK_RAM = 0x02340000      # the page as a bitmap, 0x6000
GUIDE_FILE_RAM = 0x02346000      # guide.bin's fixed part: head, page code, texts, glyphs
GUIDE_HEAD = 0x40                # bytes of its head; the page code follows
GUIDE_SAVE_RAM = 0x02358000      # what the page covers in VRAM, 0x6820
GUIDE_STAGE_RAM = 0x0235F000     # the running stage's block
GUIDE_PROGRESS_RAM = 0x02361000  # the progress block
GUIDE_PROGRESS_END = 0x02365000
NUKE_FX_RAM = 0x023BF000         # the GP02's fire scene (data/patches/qol/nuke_fx.c, carried by guide.bin): the end of the
NUKE_FX_END = 0x023C0000         # battle effects' work area; the 0x400 bytes below it hold the palette meanwhile
NUKE_HEAD_WORD = 12              # guide.bin head, word number: its offset in the file and its size
TRAMPOLINE_SPLIT = 2196          # slot >= this -> renderA atlas even on renderB path
MP_LIST_START = 0xB0C            # ModuleParams autoload-list start word
AUTOLOAD_SRC_OFF = 0x1B6860      # autoload source cursor origin (ITCM+DTCM head)

# ---------------------------------------------------------------------------
# text-macro dictionaries (0xF0xx expansion stores)
# ---------------------------------------------------------------------------
DICT_TEXT = 0x12D770             # dialogue + name macro store (4080 entries)
QOL_CAVE = (0x12C3D8, DICT_TEXT)  # cheat-page code cave (data/patches/qol), end of the retired atlas tail
DICT_SYS = 0x1444B4              # system/combat macro store

# ---------------------------------------------------------------------------
# master unit table (utid-keyed)
# ---------------------------------------------------------------------------
MASTER_TABLE = 0xB94BC
MASTER_STRIDE = 0xD8
MASTER_COUNT = 945               # raw slot count; slots aliasing the char-DB are
                                 # not units (see extract walker bound)
UNIT_NAME_FIELD = 0x00           # u32 -> name string
UNIT_CARRIER_CAP = 0x0D          # u8: carrier capacity (gameplay stat)
WEAPON_BLOCK = 0x2C              # 6 weapon sub-records
WEAPON_STRIDE = 0x1C
WEAPONS_PER_UNIT = 6

# ---------------------------------------------------------------------------
# character / pilot DB (cid-keyed)
# ---------------------------------------------------------------------------
CHARDB = 0xDCF18
CHARDB_STRIDE = 0x48
CHARDB_COUNT = 563
PILOT_NAME_FIELD = 0x04          # u32 -> name string
CHARDB_VOICESET = 0x0A           # u16: voice/quote-set id (== bark 0x05 field)

# ---------------------------------------------------------------------------
# ID commands (idn = cid*3 + slot)
# ---------------------------------------------------------------------------
IDCMD_TABLE = 0xEC994
IDCMD_STRIDE = 0x24
IDCMD_COUNT = 1413               # 471 chars x 3 slots fit before table end
IDCMD_NAME = 0x00                # u32 -> name string
IDCMD_SUMMARY = 0x08             # u32 -> summary string
IDCMD_TARGET = 0x0E              # u8 enum: 01=self-only 03=enemy-squad 05=self 09=all
IDCMD_DIDX = 0x22                # u8: detail index into DETAIL_OFFTAB
IDCMD_COND = 0x23                # u8 condition bits (bit 0x02 -> map command)
DETAIL_OFFTAB = 0xF9048          # u32[256] monotonic; string = base + u32[didx]
DETAIL_OFFTAB_N = 256
IDCMD_TARGET_NAMES = {0x01: "仅自身", 0x03: "敌队", 0x05: "自身", 0x09: "全军"}

# cut-in famous line (名台詞): parallel link table indexed by idn
CUTIN_LINK = 0x16FD64            # stride 0xC; +0x00 u16 = (cut-in record #)+1
CUTIN_LINK_STRIDE = 0xC
CUTIN_OFFTAB = 0x16EEA8          # u32[943]; record = 1dc.bin[offtab[R]:offtab[R+1]]
CUTIN_OFFTAB_N = 943
CUTIN_RESOURCE_SIZE_WORD = 0x16C444   # u32: total size of the 1dc resource
CUTIN_FILE = "1dc.bin"

# ---------------------------------------------------------------------------
# special ability / defense (utid-keyed; disasm of drawers 0x2055AB4/0x2055BD8)
# ---------------------------------------------------------------------------
OFFTAB_A = 0x1781A4              # special-ability record-offset table (u32[]) -> 1df.bin
OFFTAB_D = 0x178134              # special-defense record-offset table (u32[]) -> 1e0.bin
OFFTAB_D_WORDS = (OFFTAB_A - OFFTAB_D) // 4   # 28: the D table physically ends
                                 # where the A table begins; walking further
                                 # re-reads A words as fictional D records
                                 # (token-dangling aliases, decoder-audit find)
E71_TABLE = 0xE71B0              # per-utid special-profile table
E71_STRIDE = 0x1C
E71_DEFENSE_NAME = 0x00          # u32 -> defense type-name string
E71_DEFENSE_RIDX = 0x1B          # u8 -> 1e0 record index
ABILITY_SPLIT = 0x276            # utid <= 630: fam = (utid-1)//3
ABILITY_SUB = 0x1A4              # utid  > 630: fam = utid-420
SPECIAL_ABILITY_FILE = "1df.bin"
SPECIAL_DEFENSE_FILE = "1e0.bin"

# ---------------------------------------------------------------------------
# battle effect banks (in-battle info screen)
# ---------------------------------------------------------------------------
ABILITY_CARD_OFFTAB = 0x1775C8   # count(u32=129) + u32[129] record offsets -> 1da.bin
ABILITY_CARD_FILE = "1da.bin"
COMMAND_EFFECT_FILE = "1db.bin"  # records via the offset tables below (the
                                 # dump still lists its text runs by tokenizer)

# Every effect bank is addressed by TWO arm9 copies of a count-prefixed u32
# offset table, one per reader (status screen / in-battle info screen); the
# first RECORDS+1 words after the count run monotonic from 0 and end on the
# last record's end (the words after them are unrelated data).  The build
# repacks the banks (utils/data_files.bank_layout) and rewrites both copies.
EFFECT_BANK_OFFTABS = {
    "1da.bin": (0x1775C8, 0x177F30),
    "1db.bin": (0x177168, 0x17795C),
    "1df.bin": (0x176D7C, 0x1781A4),
    "1e0.bin": (0x176D0C, 0x178134),
}
EFFECT_BANK_RECORDS = {"1da.bin": 127, "1db.bin": 256, "1df.bin": 249, "1e0.bin": 26}
# Each table copy's reader adds the word to a CONSTANT base (same order as
# EFFECT_BANK_OFFTABS: status screen, in-battle info screen).  The status
# screen loads the four banks back to back into the bank-E scratch
# *0x021B1E20 = 0x06880000 (1e0 +4, 1df +0x444, 1db +0x1154, 1da +0x3558, a live
# buffer from +0x4524); in battle 1e0/1df are boot-resident at 0x023594EC /
# 0x0235992C, 1db reads *0x021B1E20 + 0x20000 and 1da *0x021B1E28 = 0x06418000
# (the two pointer words are never stored to; the 1da 0x06418000 copy is also
# the 编成 / 列表 ID-ability card, live-checked 2026-12-10).  Getters 0x02037794 / 0x02048804
# (1db), 0x02037BBC / 0x02055BC8 (1df), 0x02037CB4 / 0x02055CA0 (1e0), 0x0203EACC /
# 0x02055788 (1da) return ONE start word (no length), so a record that does not
# fit its file slot lives in pool A, each copy's word = (RAM - base) mod 2**32.
# The status-screen 1df reader 0x02037AD4 alone cut that word to 16 bits
# (0x02037AF4: lsls r0, #16 / lsrs r2, r0, #16); a code patch makes it a plain
# move (gate idcmd_name_glyphs (5d)).
EFFECT_BANK_BASES = {
    "1da.bin": (0x06883558, 0x06418000),
    "1db.bin": (0x06881154, 0x068A0000),
    "1df.bin": (0x06880444, 0x0235992C),
    "1e0.bin": (0x06880004, 0x023594EC),
}
# file offset of the status-screen 1df reader's former 16-bit cut and the
# bytes there now (adds r2, r0, #0 / nop)
EFFECT_BANK_1DF_STATUS_WORD = (0x37AF4, bytes.fromhex("021cc046"))

# ---------------------------------------------------------------------------
# barks (battle voice lines)
# ---------------------------------------------------------------------------
BARK_FILES = ("0.bin", "1.bin", "1dd.bin", "1de.bin", "c4f.bin")
# Each bark file is addressed by one arm9 offset table [count][count-1 offsets],
# the last offset the file length (u16 for 1dd).  Readers take a record's length
# as (tab[i+1]-tab[i]) & 0xFF, so a record (padding included) stays under 256 B.
# 0 / 1de / 1 read ONE record by offset (0/1de into the 0x400-byte file scratch
# at 0x0239F590; 1 into the whole-file load buffer *0x021B1E28, which also takes
# all of 1da.bin, 4044 B, 0x020556B0); c4f loads whole to 0x023BF800 and copies a record to
# 0x023BFFA8, which ARM7 code bounds at 0x023C0000; 1dd loads whole to the
# literal BARK_1DD_LOAD_LITERAL (JP: the shared battle scratch 0x02340000, not
# proven free past JP's 804 B), re-aimed at the ledger's 1 KB 1dd buffer.  The build
# repacks a file whose record grows (utils/data_files.bark_layout) and rewrites
# its table and its resource-size word.
BARK_OFFTABS = {"0.bin": (0x17C8C4, 4), "1.bin": (0x178BF8, 4), "1de.bin": (0x179D78, 4),
                "c4f.bin": (0x1788D4, 4), "1dd.bin": (0x191B9C, 2)}
BARK_RECORD_MAX = {"0.bin": 252, "1de.bin": 252, "1.bin": 252, "c4f.bin": 88, "1dd.bin": 252}
BARK_1DD_LOAD_LITERAL = 0x9A1DC          # file offset; loader 0x0209A0AC, also its return base
BARK_1DD_BUFFER = (0x0211BDFC, 0x400)    # ledger pool bark_1dd_buffer
BARK_FILE_MAX = {"c4f.bin": 0x023BFFA8 - 0x023BF800, "1dd.bin": BARK_1DD_BUFFER[1]}
FILE_SIZE_TABLE = 0x16BCD4       # u32 resource size per file id (the hex file name)
FILE_COUNT = 0xC50               # 0.bin .. c4f.bin, the table ends at 0x16EE14
# record grammar: 00 05 <voiceset u16> 00 06 <char_id u16> <text runs...>
# terminated 00 03 00 01 (sub-lines separated by 00 03 / 00 04 page controls)

# ---------------------------------------------------------------------------
# encyclopedia (資料館) + hangar banks
# ---------------------------------------------------------------------------
CHAR_BIO_OFFTAB = 0x191FA0       # u32[274]+sentinel -> 324.bin records
UNIT_BIO_OFFTAB = 0x191BDC       # u32[239]+sentinel -> c4b.bin records
CHAR_BIO_N, UNIT_BIO_N = 274, 239
CHAR_BIO_FILE, UNIT_BIO_FILE = "324.bin", "c4b.bin"
# per-bank resource-size words (loader allocation size, like the cut-in
# bank's CUTIN_RESOURCE_SIZE_WORD): the only u32s in arm9 equal to each
# bank's byte length, alongside the offset-table sentinels
CHAR_BIO_SIZE_WORD = 0x16C964    # u32 == len(324.bin)
UNIT_BIO_SIZE_WORD = 0x16EE00    # u32 == len(c4b.bin)
WEAPON_LIST_FILE = "31e.bin"     # bark weapon-insert names: u16 index + 00-terminated names
#: 31e is read whole into BtlLine_Next's 0x1000-byte stack buffer (sp+4, frame 0x1004)
WEAPON_LIST_FILE_MAX = 0x1000
PART_NAME_OFFTAB = 0x16B474      # u32[41] -> b6e.bin (40 parts + sentinel)
PART_CAP_OFFTAB = 0x16B518      # u32[41] -> b6f.bin
PART_COUNT = 41
#: the caption getter (0x0200F900, sole caller 0x02049A8E) returns
#: PART_CAP_RAM + table[part + 1] with a wrapping add: b6f is boot-loaded
#: there into a 0x790-byte buffer (the next one starts at 0x02378568), so a
#: translated caption lives in pool A and its word is (ram - PART_CAP_RAM) mod 2**32.
#: The drawer copies PART_CAPTION_LINES lines, each ended by 00 03, and draws
#: each at most PART_CAPTION_WIDTH codes wide (the 80px strip).
PART_CAP_RAM = 0x02377DD8
PART_CAP_FILE_MAX = 0x02378568 - PART_CAP_RAM
PART_CAPTION_LINES = 5
PART_CAPTION_WIDTH = 10
PART_REAL = 30                  # parts 0..29; 30..39 are the JP 予備 spares
#: the name getter (0x0200F910) returns table[part] (PART_NAME_OFFTAB); every
#: caller adds a base with a wrapping 32-bit add.  Six add PART_NAME_RAM, where
#: b6e is boot-loaded into a 0x1A0-byte buffer (b6f's follows at PART_CAP_RAM);
#: the unit-detail parts lines (0x02039D94 / 0x02039DBA) load their own copy
#: to *(0x021B1E20) + 0x4000 and add that base at PART_NAME_DETAIL_SITES.  A
#: translated build moves every name to pool A (word = (ram - PART_NAME_RAM)
#: mod 2**32) and re-points those two sites at PART_NAME_BASE_CAVE, which
#: returns PART_NAME_RAM in r5, so every reader resolves the same string and
#: b6e keeps its JP bytes.  The parts list cell shows PART_NAME_WIDTH codes
#: (the leading {01} blank + 10 glyphs of 8px, x 17..96; live 2026-12-10, the
#: JP maximum too): a longer name runs over the cell frame and scrollbar.
PART_NAME_WIDTH = 11
PART_NAME_RAM = 0x02377C38
PART_NAME_DETAIL_SITES = (0x39DA4, 0x39DCA)
PART_NAME_BASE_CAVE = 0x11C534
PART_NAME_FILE, PART_CAP_FILE = "b6e.bin", "b6f.bin"

# EV / character / unit gallery title resources (mode0/renderB trampoline).
# Translated high slots draw from renderA; real advances are mixed 6/8/12px,
# never a blanket fixed-cell width.
# These are coupled metadata+string-bank pairs: metadata words contain offsets
# relative to the companion bank, so the banks must be rebuilt together.
EV_GALLERY_TITLE_FILE = "43f.bin"
EV_GALLERY_CATALOG_FILE = "440.bin"
EV_GALLERY_TITLE_PREFIX = bytes.fromhex("e0 30 00")
EV_GALLERY_CATALOG_HEADER = bytes.fromhex("37 00 00 00 00 00 00 00")
EV_GALLERY_COUNT = 54
EV_GALLERY_RECORD_SIZE = 8
EV_GALLERY_TITLE_BUDGET_PX = 104

GALLERY_METADATA_STRIDE = 20
CHAR_GALLERY_METADATA_FILE = "322.bin"
CHAR_GALLERY_STRING_FILE = "323.bin"
CHAR_GALLERY_COUNT = 274
CHAR_GALLERY_ROSTER_ID = 0x0A
CHAR_GALLERY_BIO_ID = 0x0C
UNIT_GALLERY_METADATA_FILE = "b38.bin"
UNIT_GALLERY_STRING_FILE = "b39.bin"
UNIT_GALLERY_COUNT = 239
UNIT_GALLERY_ROSTER_ID = 0x08
UNIT_GALLERY_BIO_ID = 0x0A
CHAR_GALLERY_NAME_BUDGET_PX = 88
UNIT_GALLERY_NAME_BUDGET_PX = 112
LIBRARY_GALLERY_SERIES_BUDGET_PX = 104

# ---------------------------------------------------------------------------
# stage descriptors + briefing / event-text region (arm9-inline story text)
# ---------------------------------------------------------------------------
STAGE_DESC = 0x175560            # stage descriptor table
STAGE_DESC_STRIDE = 0x34
STAGE_DESC_N = 101
STAGE_DESC_LABEL = 0x0C          # u32 -> stage-number label ("第3前" ...)
STAGE_DESC_TITLE = 0x10          # u32 -> stage title
STAGE_DESC_BRIEF = 0x14          # u32 -> briefing region start (RAM)
STAGE_DESC_CARD_LABEL = 0x1C     # u32 -> stage-opening title-card label
STAGE_DESC_CARD_TITLE = 0x20     # u32 -> stage-opening title-card title
STAGE_DESC_FILE = 0x24           # u32 -> "_STGxx.bin" ASCII file name
BRIEF_LO, BRIEF_HI = 0x198555, 0x1A626B   # briefing (作戦内容) record region
BRIEF_MAX_GAP = 0x800            # per-stage briefings form ONE contiguous span
                                 # from BRIEF_LO to the last descriptor's briefing
                                 # end (real inter-briefing gaps are < 0x200); a gap
                                 # larger than this past the final descriptor start
                                 # marks the story-digest / gallery cutscenes
                                 # (『宇宙世紀0079…』 recap et al.) that render like
                                 # briefings but own no descriptor — not briefings.
EVENT_TEXT_LO, EVENT_TEXT_HI = 0x198555, 0x1AD75E   # full inline story-text region
                                 # (briefings + route/event blocks; the committed
                                 # event_text edits span 0x1985A4..0x1AD745;
                                 # 0x1AD75E is the exclusive end of the final
                                 # EV replay text block, immediately followed by
                                 # VM opcode 06 at 0x1AD75E)
EVENT_TEXT_VM_OPERAND_AUDIT_LO = 0x1AB95D
                                 # audited CALL boundary preceding EV17's
                                 # 0x1AB978 display. A 0x15 target byte at
                                 # 0x1AB95F previously swallowed that display.
                                 # This frontier also covers the EV40/EV48
                                 # tail, keeping pointer bytes non-live.

# ---------------------------------------------------------------------------
# stage event-VM (dialogue script files _STG*.bin; disassembly-audited)
# ---------------------------------------------------------------------------
STG_BASE = 0x0232C800            # fixed RAM buffer every stage file loads to
STG_OPSZ = {0x00: 0, 0x01: 0, 0x02: 4, 0x03: 2, 0x04: 1, 0x05: 2, 0x06: 2, 0x07: 0,
            0x08: 0, 0x09: 0, 0x0A: 0, 0x0B: 0, 0x0C: 0, 0x0D: 0, 0x0E: 0, 0x0F: 0,
            0x10: 0, 0x11: 0, 0x12: 0, 0x13: 6, 0x14: 1, 0x16: 4, 0x17: 1, 0x18: 2,
            0x19: 1}
STG_JUMP_OPS = (0x02, 0x13, 0x16)   # GOTO / CALL / CGOTO, u32 absolute target
STG_DISPLAY, STG_RET, STG_GOTO, STG_CGOTO = 0x15, 0x01, 0x02, 0x16
# Header of a stage file: u32 unit-record count, then six pointers in file order except the event
# main function: 0x04 squad records, 0x08 unit groups, 0x0C event main (the ONLY code entry), 0x10 map
# layers, 0x14 per-pilot stage results, 0x18 script data; the unit records follow at 0x1C.
STG_EVENT_MAIN = 0x0C
STG_SCRIPT_DATA = 0x18
STG_TABLES = 0x1C                # unit records .. script data: game data, never text
STG_SCRIPT_DATA_SIZE = 0xE4      # its fixed part; id lists nothing points at and the event code follow
STG_ID_LISTS_MAX = 0x100         # the lists take 0x5C bytes at most; a longer lead-in (_STG98, _STG99)
                                 # holds routines no event calls, with lines of their own
STG_EVENT_SCENE = 2              # the event main function's number in the dump's `scene` field

# ---------------------------------------------------------------------------
# JP string pools referenced by literal pointers in code/tables.  Sites (code
# words holding a pointer into these bands) are enumerated by the extractor's
# pointer-graph scan; the committed translations re-aim a subset of them.
# ---------------------------------------------------------------------------
POST_DICT_LABEL_BAND = (0x14AC34, 0x14BD84)  # unit-thumbnail graphics follow immediately
JP_STRING_BANDS = (
    (0xB5000, 0xB94BC),          # in-battle name/title pool (up to the master table)
    (0xF9048, 0xFC650),          # ID-command detail pool (offtab + strings)
    POST_DICT_LABEL_BAND,
)

# ---------------------------------------------------------------------------
# native special three-member TEAM attack dialogue (ARM9 resident barks)
# ---------------------------------------------------------------------------
# Matcher 02064C4C walks these 15 rows (first complete match wins), while the
# player 02064AA4 reads their sequence pointer.  This is a separate owner from
# the ordinary TEAM quotes in 1de.bin.  The fields are predicates, not three
# fixed speaker slots: each must match one of the current battle members.
SPECIAL_TEAM_TABLE = 0x16AC64
SPECIAL_TEAM_TABLE_STRIDE = 0x1C
SPECIAL_TEAM_COUNT = 15
SPECIAL_TEAM_CONDITION_COUNT = 3
SPECIAL_TEAM_CONDITION_STRIDE = 8  # u16 profile, cid, family; u8 flag, unused
SPECIAL_TEAM_TEXT_LO = 0x16A5E0
SPECIAL_TEAM_TEXT_HI = SPECIAL_TEAM_TABLE
SPECIAL_TEAM_RECORD_HEADER_SIZE = 8  # 00 05 voiceset(u16) 00 06 cid(u16)
SPECIAL_TEAM_PAGE_CONTROL = bytes.fromhex("00 03")
SPECIAL_TEAM_CONTINUE = bytes.fromhex("00 03 00 02")
SPECIAL_TEAM_FINAL = bytes.fromhex("00 03 00 01")

# Tactical map. Mecha_GetIconId reads the sprite number from the master record.
MAP_UNIT_COUNT = 676             # including the sentinel, records 610..630 are reserved
MAP_ICON_FIELD = 8
MAP_ICON_BASE = 0x14BD84
MAP_ICON_STRIDE = 9 * 32         # 3 × 3 4bpp tiles
MAP_ICON_COUNT = 250
MAP_ICON_PALETTE = 0x15D6C4
MAP_ICON_MARKS = 0x15D8C8        # 2, 3, acted
MAP_ICON_RAM = 0x023A8000        # battle FX scratch during the field, above the cursor's HP bar pack
MAP_ICON_END = NUKE_FX_RAM - 0x400  # the nuke palette is below the code
MAP_ICON_HEAD_WORD = 14          # guide.bin final two header words, independent of the page and GP02
MAP_ICON_ART_COUNT = 216
MAP_ICON_X3 = 62                 # 1-based slot, master IDs 217..219
MAP_ICON_RIDS = 4 + 64 * 2       # magic and RGB555 palette
MAP_ICON_ART = MAP_ICON_RIDS + MAP_UNIT_COUNT
MAP_ICON_RECORD = 2 * 16 + MAP_ICON_STRIDE
MAP_ICON_SIZE = MAP_ICON_ART + (MAP_ICON_ART_COUNT + 1) * MAP_ICON_RECORD  # last is X3 facing right
