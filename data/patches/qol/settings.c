/* The 設定 screen. The shared option in the system record selects the field icons.
   Chinese additionally lets the user resize the speaker name (nameplate.c).
   Draw all choices from the 3e4 resource beside their 3e3 labels.
   Replaces BstgConfig_ChangeValue, _DrawRowCursor and _DrawValues (0x020509C8..0x02051370). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
typedef signed int s32;

typedef struct ConfigWork {             /* on BstgConfig_Main's stack */
    u8 row, rows, oldStyle, sprite, phase; /* obsolete choice count now holds the original map setting */
    u8 oldName;                           /* padding: original speaker size */
    u8 saved[7];                        /* the main loop's own copies follow it; [6] = own battles */
} ConfigWork;

typedef struct SpriteObj {
    void* data;
    u16 flags, tileBase, palBase;
    s16 x, y;
    u16 frameTimer;
    u8 depth, anim, frame;
    u8 rest[0x1D];
} SpriteObj;
_Static_assert(sizeof(SpriteObj) == 0x30, "SpriteObj");

void BgMap_CopyRect(u16* map, s32 sx, s32 sy, s32 dx, s32 dy, s32 w, s32 h);
void BgMap_SetTilePalette(u16* map, u16 x, u16 y, s32 pal);
void Sound_PlaySE(s32 id);
void Config_SetOwnBattleAnim(s32 v);
extern SpriteObj g_SpriteRecs[];

#define MAP       ((u16*)0x0600E000)
#define CONFIG    0x0227CCDC            /* g_Config */
#define NAME_SIZE 0x0227E2D5            /* cheat.c CHEAT[13]: 1 = small, anything else = large */
#define MAP_STYLE 0x0227E2D6            /* map_icons.c: 1 = original, anything else = new */
#define SE_CURSOR 0x91
#define SE_BUZZER 0x84
#define FOCUS     0xE                   /* the focused copies stand 14 cells to the right */

enum { V_PLAIN, V_PAGE, V_ONOFF, V_BINARY };
typedef struct Row {
    u32 addr;
    u8 kind, n, w;                      /* values, cells of one */
    u8 x, y;                            /* the first value's cell */
    u8 off, on;                         /* its map rows from column 32: all values, the chosen one */
    u8 anim;                            /* the cursor frame */
} Row;
static const Row s_row[] = {
    { CONFIG + 0, V_PLAIN, 4, 2, 0x14, 3, 0x00, 0x08, 0x68 },     /* text speed */
    { CONFIG + 1, V_PAGE, 4, 2, 0x14, 5, 0x10, 0x12, 0x68 },      /* page speed 1, 2, 3, A (0) */
    { CONFIG + 2, V_ONOFF, 2, 4, 0x17, 7, 0x02, 0x0A, 0x69 },     /* B skips */
    { NAME_SIZE, V_BINARY, 2, 4, 0x17, 9, 0x04, 0x0C, 0x69 },       /* names: large, small */
    { MAP_STYLE, V_BINARY, 2, 4, 0x17, 11, 2, 10, 0x69 },          /* map icons: new, original */
    { CONFIG + 3, V_ONOFF, 2, 4, 0x17, 13, 0x02, 0x0A, 0x69 },    /* command confirmation */
    { CONFIG + 5, V_PLAIN, 3, 4, 0x13, 15, 0x06, 0x0E, 0x69 },    /* battle order */
    { CONFIG + 8, V_ONOFF, 2, 4, 0x17, 17, 0x02, 0x0A, 0x69 },    /* other armies' battles */
    { CONFIG + 6, V_ONOFF, 2, 4, 0x17, 19, 0x02, 0x0A, 0x69 },    /* own battles */
};
/* Read the same "cmp r1, #last" immediate BstgConfig_Main uses for 決定.
   The English build keeps the JP nameplate, so omits that row (last = 8). */
#define ROWS (*(const volatile u8*)0x0205082E)
_Static_assert(sizeof s_row / sizeof s_row[0] == 9, "settings rows");
static const Row* row(s32 i) {
    return &s_row[i + (i >= 3 && ROWS == 8)];
}

static s32 column(const Row* r) {
    u8 v = *(volatile u8*)r->addr;
    switch (r->kind) {
    case V_PAGE: return (v + 3) & 3;
    case V_ONOFF: return !v;
    case V_BINARY: return v == 1;
    default: return v;
    }
}

static void draw(const Row* r, s32 focus) {
    s32 c = column(r);
    if (r->addr == MAP_STYLE) {
        /* Both labels fit in the unused columns beside the two copies of ON/OFF.
           (the original one first; the default, new, is shown first).
           Select the bevel by source row and set the focus palette explicitly. */
        for (s32 i = 0; i < 2; i++) {
            s32 x = r->x + i * r->w;
            BgMap_CopyRect(MAP, 40 + FOCUS * !i, i == c ? r->on : r->off, x, r->y, r->w, 2);
            for (s32 j = 0; j < r->w; j++)
                for (s32 k = 0; k < 2; k++)
                    BgMap_SetTilePalette(MAP, x + j, r->y + k, focus ? 4 : 2);
        }
        return;
    }
    c *= r->w;
    BgMap_CopyRect(MAP, 0x20 + focus, r->off, r->x, r->y, r->n * r->w, 2);
    BgMap_CopyRect(MAP, 0x20 + focus + c, r->on, r->x + c, r->y, r->w, 2);
}

static void decide_palette(s32 pal) {
    s32 x, y;
    for (x = 0x18; x < 0x1E; x++)
        for (y = 0x15; y < 0x18; y++)
            BgMap_SetTilePalette(MAP, x, y, pal);
}

/* 0x0205078E, 0x020508DA */
void Set_DrawValues(ConfigWork* w) {
    s32 i;
    for (i = 0; i < ROWS; i++)
        draw(row(i), 0);
    decide_palette(2);
}

/* 0x02050788, `bl BstgConfig_InitBg`: once per visit */
void BstgConfig_InitBg(ConfigWork* w);
void Set_InitBg(ConfigWork* w) {
    w->oldName = *(volatile u8*)NAME_SIZE;
    w->oldStyle = *(volatile u8*)MAP_STYLE;
    BstgConfig_InitBg(w);
}

/* 0x02050794, 0x020508E0, 0x020508FA */
void Set_DrawRowCursor(ConfigWork* w) {
    SpriteObj* s = &g_SpriteRecs[w->sprite - 1];
    s32 x = 0x17, y = 0x15, anim = 0x26;
    if (w->row < ROWS) {
        const Row* r = row(w->row);
        x = r->x + column(r) * r->w;
        y = r->y;
        anim = r->anim;
        draw(r, FOCUS);
    } else {
        decide_palette(4);
    }
    s->anim = anim;
    s->frame = 0;
    s->frameTimer = 0;
    s->flags &= ~0x5000;
    s->x = x * 8;
    s->y = y * 8;
}

/* 0x0205081A, 0x0205086A: the values stand in a line, no wrap */
void Set_ChangeValue(ConfigWork* w, s32 dir) {
    const Row* r;
    s32 c;
    if (w->row >= ROWS)
        return;
    r = row(w->row);
    c = column(r) + dir;
    if (c < 0 || c >= r->n) {
        Sound_PlaySE(SE_BUZZER);
        return;
    }
    *(volatile u8*)r->addr = r->kind == V_PAGE ? (c + 1) & 3 : r->kind == V_ONOFF ? !c : c;
    Sound_PlaySE(SE_CURSOR);
}

/* 0x02050806, `bl Config_SetOwnBattleAnim`, the last of B's restores; the load before it is gone, r0 = w */
void Set_Cancel(ConfigWork* w) {
    *(volatile u8*)NAME_SIZE = w->oldName;
    *(volatile u8*)MAP_STYLE = w->oldStyle;
    Config_SetOwnBattleAnim(w->saved[6]);
}
