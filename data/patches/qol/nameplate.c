/* Speaker plate of the dialogue window (story dialogue and battle quotes) in the 12x12 dialogue font, 14 cells wide (JP: 8x16 font, 10 cells).
   Every other screen keeps the 8 px names, so the name stays one string in the renderB table; Plate_CommitName turns
   its cells into atlas cells with the map utils/speaker_plate.py builds at L.PLATE_MAP_RAM. The Chinese editions
   only: the English build puts the JP plate back (code_patches.json entries with "edition": "zh").
   The 設定 row 对话姓名 (settings.c) set to 小 gives the JP plate: the 8 px name and the 10-cell frame. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int s32;

typedef struct TextWork {
    u8* buf;
    u16 x, row, w, h;
    u8 colors[4];
    u16 pal, penX, penY, tile, count;
    u16 codes[0x21];
    u16* map;
    u8* cellAttr;
    u32 flags;                          /* bit 0: font 1, the 12x12 atlas */
} TextWork;

void Text_DrawCodes(TextWork* tw);
void TextWork_CommitMain(TextWork* tw);
void Win_SetRect(s32 win, s32 x1, s32 y1, s32 x2, s32 y2);
void BgMap_CopyRectAttr(u16* map, s32 x, s32 y, void* screen, s32 z, s32 chr, s32 pal);

extern const u16 g_PlateMap[][2];       /* {renderB cell, atlas cell}, ends with 0, 0 */
extern volatile u16 g_EventSpeaker;     /* g_EventData.speaker */

#define PLATE_W 14
#define JP_W    10
#define DOT     0xDB                    /* the renderB cell of the middle dot */
#define PEN_Y   3                       /* 12 px ink on the rows of the JP 8x16 ink */
#define SMALL   (*(volatile u8*)0x0227E2D5 == 1)    /* settings.c NAME_SIZE */

/* replaces `bl TextWork_CommitMain(&name)` in MsgWin_DrawText: the name has been parsed into tw->codes (padded with
   cell 0 to 10) and drawn in font 0; draw it again in font 1 on a surface as wide as the name sprite and send that
   instead */
void Plate_CommitName(TextWork* tw) {
    u32 surface[PLATE_W * 2 * 8];
    volatile u32* p = surface;
    const u32* jp = (const u32*)tw->buf;    /* the name in font 0, 10 cells a row */
    s32 i, trim, x = 0;
    u32 c, full;

    do
        *p++ = 0;
    while (p != surface + PLATE_W * 2 * 8);
    tw->buf = (u8*)surface;
    tw->w = PLATE_W;
    tw->penX = tw->penY = 0;
    if (g_EventSpeaker && SMALL) {
        for (i = 0; i < JP_W * 8; i++) {
            surface[i] = jp[i];
            surface[PLATE_W * 8 + i] = jp[JP_W * 8 + i];
        }
    } else if (g_EventSpeaker) {
        full = tw->codes[9];            /* 10 characters (two of them dots) only fit with narrow dots */
        tw->flags |= 1;
        tw->penY = PEN_Y;
        tw->count = 1;
        for (i = 0; i < 10 && (c = tw->codes[i]) != 0; i++) {
            const u16 (*m)[2] = g_PlateMap;
            while ((*m)[0] && (*m)[0] != c)
                m++;
            trim = full && c == DOT ? 2 : 0;
            tw->penX = x - trim;
            x += 12 - trim * 2;
            tw->codes[0] = (*m)[1];     /* the one cell that is drawn; codes[i] is read before */
            Text_DrawCodes(tw);
        }
    }
    TextWork_CommitMain(tw);
}

/* replaces `bl BgMap_CopyRectAttr` where the plate's frame (c31 screen 0, 12x2 cells) is drawn: move its right edge
   4 cells to the right, repeat the cell before it, and let window 1 (the plate's translucent green) cover them */
void Plate_DrawFrame(u16* map, s32 x, s32 y, void* screen, s32 z, s32 chr, s32 pal) {
    s32 r, i;
    BgMap_CopyRectAttr(map, x, y, screen, z, chr, pal);
    if (SMALL)
        return;
    Win_SetRect(1, 0xC, 0x8A, 0x65 + (PLATE_W - JP_W) * 8, 0x98);
    map += y * 32 + x + JP_W;
    for (r = 0; r < 2; r++, map += 32) {
        map[1 + PLATE_W - JP_W] = map[1];
        for (i = 1; i <= PLATE_W - JP_W; i++)
            map[i] = map[0];
    }
}
