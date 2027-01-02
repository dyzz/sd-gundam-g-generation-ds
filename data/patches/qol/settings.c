/* The 設定 screen with more rows: 对话姓名 大 / 小 (the speaker plate's name size, nameplate.c; Chinese editions only)
   and 游戏速度 1 倍 / 2 倍 (speed.c; every edition).

   Linked over BstgConfig_ChangeValue, BstgConfig_DrawRowCursor and BstgConfig_DrawValues (0x020509C8..0x02051370),
   whose only callers, in BstgConfig_Main, call these: the three did the same thing once per row, here a table does.
   Both stand behind the other message settings; 3e3.json "chinese_layout" (English: image_text.json "layout") draws
   their labels and moves the rows below them to the same lines as s_row. The English build sets Set_English and the
   row count of BstgConfig_Main (code_patches.json "en_hex"). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
typedef signed int s32;

typedef struct ConfigWork {             /* on BstgConfig_Main's stack */
    u8 row, rows, nChoices, sprite, phase;
    u8 entry;                           /* padding in the original: on entry, bit 0 small names, bit 1 double speed */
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
#define SPEED     0x0227E2D7            /* cheat.c CHEAT[15]: 1 = double, anything else = normal (speed.c) */
#define SE_CURSOR 0x91
#define SE_BUZZER 0x84
#define FOCUS     0xE                   /* the focused copies stand 14 cells to the right */

enum { V_PLAIN, V_PAGE, V_ONOFF, V_NAME, V_SPEED };
typedef struct Row {
    u32 addr;
    u8 kind, n, w;                      /* values, cells of one */
    u8 x, y;                            /* the first value's cell */
    u8 off, on;                         /* its map rows from column 32: all values, the chosen one */
    u8 anim;                            /* the cursor frame */
} Row;
#define ROW_TEXT          { CONFIG + 0, V_PLAIN, 4, 2, 0x14, 3, 0x00, 0x08, 0x68 }     /* text speed */
#define ROW_PAGE          { CONFIG + 1, V_PAGE, 4, 2, 0x14, 5, 0x10, 0x12, 0x68 }      /* page speed 1, 2, 3, A (0) */
#define ROW_SKIP          { CONFIG + 2, V_ONOFF, 2, 4, 0x17, 7, 0x02, 0x0A, 0x69 }     /* B skips */
#define ROW_NAME          { NAME_SIZE, V_NAME, 2, 4, 0x17, 9, 0x04, 0x0C, 0x69 }       /* names: large, small */
#define ROW_SPEED(y)      { SPEED, V_SPEED, 2, 4, 0x17, y, 0x02, 0x0A, 0x69 }          /* game speed: 1, 2 */
#define ROW_CONFIRM(y)    { CONFIG + 3, V_ONOFF, 2, 4, 0x17, y, 0x02, 0x0A, 0x69 }     /* command confirmation */
#define ROW_ORDER(y)      { CONFIG + 5, V_PLAIN, 3, 4, 0x13, y, 0x06, 0x0E, 0x69 }     /* battle order */
#define ROW_OTHER(y)      { CONFIG + 8, V_ONOFF, 2, 4, 0x17, y, 0x02, 0x0A, 0x69 }     /* other armies' battles */
#define ROW_OWN(y)        { CONFIG + 6, V_ONOFF, 2, 4, 0x17, y, 0x02, 0x0A, 0x69 }     /* own battles */
static const Row s_row[9 + 8] = {
    ROW_TEXT, ROW_PAGE, ROW_SKIP, ROW_NAME, ROW_SPEED(11), ROW_CONFIRM(13), ROW_ORDER(15), ROW_OTHER(17), ROW_OWN(19),
    ROW_TEXT, ROW_PAGE, ROW_SKIP, ROW_SPEED(9), ROW_CONFIRM(12), ROW_ORDER(14), ROW_OTHER(16), ROW_OWN(18),  /* English */
};
/* the English build writes 1 here (build_cave.py "en_hex"); volatile, so the word is read */
const volatile u32 Set_English = 0;
#define ROWS    (Set_English ? 8 : 9)   /* the row 決定 */
#define ROW(i)  (&s_row[(Set_English ? 9 : 0) + (i)])

static s32 column(const Row* r) {
    u8 v = *(volatile u8*)r->addr;
    switch (r->kind) {
    case V_PAGE: return (v + 3) & 3;
    case V_ONOFF: return !v;
    case V_NAME:
    case V_SPEED: return v == 1;
    default: return v;
    }
}

static void draw(const Row* r, s32 focus) {
    s32 i, c = column(r) * r->w;
    if (r->kind == V_SPEED) {           /* 1倍 stands right of 开 / 关, 2倍 right of 大 / 小 */
        for (i = 0; i < 2; i++)
            BgMap_CopyRect(MAP, 0x28 + focus, (i * 4 == c ? r->on : r->off) + i * 2, r->x + i * 4, r->y, 4, 2);
        return;
    }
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
        draw(ROW(i), 0);
    decide_palette(2);
}

/* 0x02050788, `bl BstgConfig_InitBg`: once per visit */
void BstgConfig_InitBg(ConfigWork* w);
void Set_InitBg(ConfigWork* w) {
    w->entry = (*(volatile u8*)NAME_SIZE == 1) | (*(volatile u8*)SPEED == 1) << 1;
    BstgConfig_InitBg(w);
}

/* 0x02050794, 0x020508E0, 0x020508FA */
void Set_DrawRowCursor(ConfigWork* w) {
    SpriteObj* s = &g_SpriteRecs[w->sprite - 1];
    s32 x = 0x17, y = 0x15, anim = 0x26;
    if (w->row < ROWS) {
        const Row* r = ROW(w->row);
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
    r = ROW(w->row);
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
    *(volatile u8*)NAME_SIZE = w->entry & 1;
    *(volatile u8*)SPEED = w->entry >> 1;
    Config_SetOwnBattleAnim(w->saved[6]);
}
