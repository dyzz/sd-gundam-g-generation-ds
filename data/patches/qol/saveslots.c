/* Nine save slots (three pages of the original three cards) for the save and load screens.

   The backup is a log ring of 26 blocks of 0x2600 bytes (256 KB FLASH): every save writes the system record and the
   slot's record to new blocks, and the newest block of each logical slot is its current state (Save_ScanBlocks
   0x02085C88). The original kept four logical slots (0..2 the save slots, 3 the system record) in fixed arrays of
   four, and its screens show three cards. Here the logical slots are 0..9: screen slot u (0..8, page u / 3, row
   u % 3) is logical slot u for u < 3 and u + 1 above, so the system record stays slot 3 and a save made by the
   original game reads unchanged. With ten newest blocks kept, 16 of the 26 blocks still rotate.

   Two parts:
   - Svc_* (section .savecore): the block scan, the free-block list, the newest block of a slot, the card summaries of
     the shown page and the "continue" test of the title. They are linked over the original summary / scan
     functions 0x02085AD8..0x02085D48, whose callers now call these (build_cave.py), so those bytes are dead.
     The free-block list puts the slot's own newest block last: the original could write over it when the ring came
     round to it, so a power cut in that write lost the slot.
   - Svu_* (pool A, after the guide's resident part): the screen. The menus pass their cursor row (0..2) to the
     load / write functions; the wrappers turn row and page into the logical slot. L / R and LEFT / RIGHT turn the
     page; UP on the first row and DOWN on the last one go on to the next page (the original cursor already wraps
     there). The header shows the page as the 金手指 page labels do (（LR）1／3); on pages 2 and 3 the number tabs of
     the cards show 4..9, drawn in the art's own style over its 1..3. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

typedef struct TextWork {
    u8* buf; u16 x, row, w, h; u8 colors[4]; u16 pal, penX, penY, tile, count; u16 codes[0x21];
    u16* map; u8* cellAttr; u32 flags;
} TextWork;

typedef struct SaveMenu {                      /* include/rest_E.h of the decomp */
    u8* cards; u8* pack; u8 slot, isLoad, mode, textBank; u16 spr[16];
} SaveMenu;

typedef struct BlockHeader {
    s32 seq; u8 type, slot, sub, pad; u16 magic, start;
} BlockHeader;

/* game functions (addresses in qol.ld) */
s32 Backup_ReadBlock(u32 offset, void* dst, u32 size);
u16 Save_Crc16(const u8* p, s32 len);
s32 Save_IsValidMagic(u16 magic);
s32 Save_LoadSlot(s32 slot);
s32 Save_WriteBackstageSlot(s32 slot);
s32 Save_WriteMapSlot(s32 slot, s32 sub);
void SaveMenu_DrawCards(SaveMenu* m, s32 skip);
void SaveMenu_DrawHeader(SaveMenu* m);
void SaveMenu_CopyBgMaps(SaveMenu* m);
s32 SaveMenu_ReadCards(SaveMenu* m);
void Save_FatalErrorHalt(SaveMenu* m);
s32 Sub_Update(void* req);
void Sound_PlaySE(s32 se);
void Mem_Fill(s32 ch, u32 value, void* dst, u32 size, s32 width);
void TextWork_InitMode0(TextWork* tw, u16* map);
void Text_DrawStringBuffered(TextWork* tw, u16 x, u16 y, const u8* s, s32 n);

#define NO_LABEL_TABLE
#include "strings.h"                             /* I_PG1.., and cheat.c's s_str: the English build re-aims
                                                    its entries, so the page label is read through it */

#define REG16(a) (*(volatile u16*)(a))
#define PAD_TRIG REG16(0x021B687C)
#define SE_CURSOR 0x91

#define BLOCKS      26
#define BLOCK_SIZE  0x2600
#define LOGICAL     10          /* logical slots 0..9; 3 is the system record */
#define PAGES       3
#define CARD_SIZE   0x7AC       /* SaveSummary */
#define SAVE_MAP    ((u8*)0x022851D0)   /* g_SaveMap, map record "IF" */
#define SAVE_BSTG   ((u8*)0x02282B54)   /* g_SaveBackstage, BackStage record "SB" */

/* ---- core: over the original summary / scan functions ---- */

u8 svc_page;                                     /* the page the screens show, 0..2 */
static u8 svc_latest[LOGICAL];                   /* newest block of each logical slot, 0xFF none */
static u8 svc_type[LOGICAL];                     /* its record type */
static u8 svc_next;                              /* the block after the newest one */
static s32 svc_seq;                              /* the next sequence number */

/* Save_ScanBlocks for ten logical slots */
static s32 Svc_Scan(void) {
    BlockHeader h;
    s32 seq[LOGICAL];
    s32 newest = -1, max = -1, err = 0, i;
    for (i = 0; i < LOGICAL; i++) {
        svc_latest[i] = 0xFF;
        seq[i] = -1;
    }
    for (i = 0; i < BLOCKS; i++) {
        err = Backup_ReadBlock(i * BLOCK_SIZE, &h, sizeof h);
        if (err)
            break;
        if (!Save_IsValidMagic(h.magic))
            continue;
        if (h.seq > max) {
            max = h.seq;
            newest = i;
        }
        if (h.slot < LOGICAL && h.seq > seq[h.slot]) {
            seq[h.slot] = h.seq;
            svc_latest[h.slot] = i;
            svc_type[h.slot] = h.type;
        }
    }
    svc_seq = max + 1;
    svc_next = newest + 1 == BLOCKS ? 0 : newest + 1;     /* newest -1 (empty backup): block 0 */
    return err;
}

static u32 Svc_Logical(u32 row) {
    u32 u = svc_page * 3 + row;
    return u < 3 ? u : u + 1;
}

/* replaces Save_ListFreeBlocks (0x02085BF4): the blocks a write to slot may use, from the ring position on, every
   block but the newest one of each other slot; the slot's own newest block comes last */
s32 Svc_ListFree(s32 slot, u8* list, s32* count, s32* seq) {
    s32 err = Svc_Scan(), n = 0, own = -1, i, j;
    u32 b = svc_next;
    *seq = svc_seq;
    for (i = 0; i < BLOCKS && !err; i++) {
        for (j = 0; j < LOGICAL && svc_latest[j] != b; j++)
            ;
        if (j == LOGICAL)
            list[n++] = b;
        else if (j == slot)
            own = b;
        if (++b == BLOCKS)
            b = 0;
    }
    if (own >= 0)
        list[n++] = own;
    *count = n;
    return err;
}

/* replaces Save_GetLatestBlock (0x02085C64) */
s32 Svc_GetLatest(s32 slot, u8* block) {
    s32 err = Svc_Scan();
    *block = svc_latest[slot];
    return err;
}

/* replaces Save_ReadSlotSummaryAll (0x02085AD8): the three cards of the shown page. As the original: the newest
   record's first 0x7AC bytes when its CRC holds; else the status word (+8) is 1 (CRC), 2 (read error, stops) or
   3 (unknown type) */
s32 Svc_ReadCards(u8* out) {
    s32 err, row;
    u32 i;
    for (i = 0; i < 3 * CARD_SIZE / 4; i++)
        ((u32*)out)[i] = 0;
    err = Svc_Scan();
    if (err)
        return err;
    for (row = 0; row < 3; row++, out += CARD_SIZE) {
        u32 slot = Svc_Logical(row), b = svc_latest[slot], size, len;
        u8* rec;
        if (b == 0xFF)
            continue;
        if (svc_type[slot] == 1) {
            rec = SAVE_MAP, size = 0x25C0, len = 0x25B6;
        } else if (svc_type[slot] == 0) {
            rec = SAVE_BSTG, size = 0x830, len = 0x826;
        } else {
            *(u16*)(out + 8) = 3;
            continue;
        }
        err = Backup_ReadBlock(b * BLOCK_SIZE, rec, size);
        if (err) {
            *(u16*)(out + 8) = 2;
            return err;
        }
        if (*(u16*)(rec + 8 + len) == Save_Crc16(rec + 8, len)) {
            for (i = 0; i < CARD_SIZE / 4; i++)
                ((u32*)out)[i] = ((u32*)rec)[i];
        } else {
            *(u16*)(out + 8) = 1;
        }
    }
    return 0;
}

/* replaces Save_AnySlotValid (0x020838B8), the title's "continue" test: a read error as it is, else whether any
   save slot has a record */
s32 Svc_AnyValid(void) {
    s32 err = Svc_Scan(), i;
    if (err)
        return err;
    for (i = 0; i < LOGICAL; i++)
        if (i != 3 && svc_latest[i] != 0xFF)
            return 1;
    return 0;
}

/* the menus' calls with the cursor row */
s32 Svc_LoadSlot(s32 row) { return Save_LoadSlot(Svc_Logical(row)); }
s32 Svc_WriteBackstage(s32 row) { return Save_WriteBackstageSlot(Svc_Logical(row)); }
s32 Svc_WriteMap(s32 row, s32 sub) { return Save_WriteMapSlot(Svc_Logical(row), sub); }

/* ---- screen: pool A ---- */

#define WORK_TEXT  ((u16*)0x0601E000)            /* work map of the card texts (BG0) */
#define WORK_FRAME ((u16*)0x0601E800)            /* work map of the card frames (BG1) */
#define CHR(n)     ((volatile u32*)(0x06000000 + (n) * 32))
#define TAB_TOP    0x4D                          /* c34's number-tab tiles of card "1": top, middle, bottom */
#define TAB_BOTTOM 0x62
#define OWN_TILES  0x300                         /* label (16 tiles) and tab digits (9), one set per text bank: BG
                                                    characters after the cards' two text banks 0x100 / 0x200 (they
                                                    fill theirs up to 0xDB), below 0x400, the most a map entry
                                                    reaches; no map of these screens draws them (the confirm and
                                                    busy windows are text sprites) */
#define DIGIT_TILE 0x10

/* the tab digits 4..9, ten rows of eight 2-bit pixels (pixel 0 in the low bits; 0..3 = colours 1, a, d, e of
   palette 2: the tab, the edges, the face), in the shape of the art's 1..3; generated by build_cave.py from
   SAVE_DIGITS there */
#include "saveslots_digits.h"

/* one row as a 4-bit tile row */
static u32 Svu_Row(u32 bits) {
    u32 out = 0, p;
    for (p = 0; p < 8; p++)
        out |= ((0xEDA1u >> (((bits >> (2 * p)) & 3) * 4)) & 0xF) << (4 * p);
    return out;
}

static SaveMenu* svu_menu;
static u8 svu_row;                               /* the cursor row of the last frame */

/* number tabs 4..9: card i's tab is column 1, rows 7i+5..7i+7 of the frame map */
static void Svu_DrawTabs(u32 own) {
    u32 i, r;
    for (i = 0; i < 3; i++) {
        const u16* d = svu_digits[(svc_page - 1) * 3 + i];
        u32 t = own + DIGIT_TILE + i * 3;
        for (r = 0; r < 7; r++)
            CHR(t)[r] = CHR(TAB_TOP)[r];
        CHR(t)[7] = Svu_Row(d[0]);
        for (r = 0; r < 8; r++)
            CHR(t + 1)[r] = Svu_Row(d[1 + r]);
        CHR(t + 2)[0] = Svu_Row(d[9]);
        for (r = 1; r < 8; r++)
            CHR(t + 2)[r] = CHR(TAB_BOTTOM)[r];
        for (r = 0; r < 3; r++)
            WORK_FRAME[(i * 7 + 5 + r) * 32 + 1] = 0x2000 | (t + r);
    }
}

/* SaveMenu_DrawCards' six calls: then the page label, and the tabs of pages 2 and 3 */
void Svu_DrawCards(SaveMenu* m, s32 skip) {
    TextWork tw;
    u32 own, i;
    SaveMenu_DrawCards(m, skip);
    svu_menu = m;
    svu_row = m->slot;
    if (skip)
        return;
    own = OWN_TILES + (((m->textBank - 1) & 1) ? 0 : 0x20);   /* follows the cards' text bank 0x100 / 0x200 */
    for (i = 0; i < sizeof tw / 4; i++)
        ((u32*)&tw)[i] = 0;
    TextWork_InitMode0(&tw, WORK_TEXT);
    tw.flags |= 2;                               /* glyph colour 0 transparent, as the cards */
    tw.h = 2;
    tw.tile = own;
    tw.pal = 0xF;
    Text_DrawStringBuffered(&tw, 168, 0, s_str[I_PG1 + svc_page], 0);
    if (svc_page)
        Svu_DrawTabs(own);
}

/* Sub_Update's call in both menu loops (after the cursor moved): turn the page. The menu's own UP / DOWN wrap
   the row (2 -> 0, 0 -> 2); by the time this runs the key state may read 0 already (the cursor sound), so the
   wrap is told by the row itself */
s32 Svu_Frame(void* req) {
    u32 trg = PAD_TRIG;
    s32 ret = Sub_Update(req);
    SaveMenu* m = svu_menu;
    s32 step = 0;
    if (m == 0)
        return ret;
    if (m->slot != svu_row) {
        step = m->slot == 0 && svu_row == 2 ? 1 : m->slot == 2 && svu_row == 0 ? -1 : 0;
        svu_row = m->slot;
    } else if (trg & 3) {
        return ret;
    } else if (trg & 0x220) {                    /* L, LEFT */
        step = -1;
        Sound_PlaySE(SE_CURSOR);
    } else if (trg & 0x110) {                    /* R, RIGHT */
        step = 1;
        Sound_PlaySE(SE_CURSOR);
    }
    if (step) {
        svc_page = step < 0 ? (svc_page ? svc_page - 1 : PAGES - 1) : (svc_page == PAGES - 1 ? 0 : svc_page + 1);
        if (SaveMenu_ReadCards(m))
            Save_FatalErrorHalt(m);
        Mem_Fill(3, 0, WORK_TEXT, 0x800, 0x20);
        SaveMenu_DrawHeader(m);
        Svu_DrawCards(m, 0);
        SaveMenu_CopyBgMaps(m);
    }
    return ret;
}
