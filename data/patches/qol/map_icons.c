/* Tactical field only.  The JP icons, palettes and all roster readers remain intact.
   Enter / restore reloads our bank after anything that owned the battle scratch. */
#include "guide.h"

#define STYLE U8(0x0227E2D6)          /* 1 = the original icons, anything else (0 in every older save) = the new ones */
#define BG1 R16(0x0400000A)
#define BG2 R16(0x0400000C)
#define TILES ((volatile u16*)0x06010000)
#define MARKS ((const u32*)(0x02000000 + MAP_ICON_MARKS))
#define MAPUNIT(uid) ((const u8*)(0x0228F490 + 94 * (uid)))
#define MAGIC 0x3332494D
#define X3 MAP_ICON_X3
#define X3_RIGHT (MAP_ICON_ART_COUNT + 1)

typedef struct {
    u8 inks[2][16]; /* normal, acted */
    u32 tiles[72];
} Badge;
typedef struct {
    u32 magic;
    u16 pal[64];
    u8 rid[MAP_UNIT_COUNT];
    Badge art[X3_RIGHT];
} MapBank;
#define BANK ((const MapBank*)MAP_ICON_RAM)
_Static_assert(sizeof(MapBank) == MAP_ICON_SIZE, "map icon ABI");

void UnitPal_LoadMain4(s32 slot, s32 fade, s32 obj);
void Mecha_BuildIconSprite(u32 rid, u32 mode, volatile u32* dst);
void Unit_BuildIconTiles(u32 uid, void* dst, u32 flags);
void Pal_LoadMainBg(const void* p, s32 from, s32 slot, s32 count, s32 fade);
s32 Cell_CountUnits(s32 x, s32 y);
s32 MapCell_Get(s32 x, s32 y, s32 i);
s32 Unit_GetIconPalette(u32 uid);

void Icon_Load(void) {
    union {
        Head hdr;
        u32 magic;
    } head;
    u8* dst;
    UnitPal_LoadMain4(0, 0, 0);
    if (STYLE == 1) return;
    dst = (u8*)&head;
    File_LoadPart("guide.bin", &dst, 0, sizeof(head));
    if (head.magic != 0x32454447 || head.hdr.iconSize != sizeof(MapBank)) return;
    dst = (u8*)BANK;
    File_LoadPart("guide.bin", &dst, head.hdr.icons, sizeof(MapBank));
    if (BANK->magic != MAGIC) return;
    /* 80 slots × 9 tiles plus the blank tile fit below the menu screens.
       Text BG1/2 only; palette indexes 64..255 still belong to terrain and UI. */
    BG1 |= 0x80;
    BG2 |= 0x80;
    Mem_Fill(3, 0, (void*)TILES, 64, 32);
    Pal_LoadMainBg(BANK->pal, 0, 0, 4, 0);
}

static const Badge* lookup(u32 rid, u32* mirror) {
    if (STYLE == 1 || !(BG1 & 0x80) || BANK->magic != MAGIC || rid >= MAP_UNIT_COUNT) return 0;
    u32 n = BANK->rid[rid];
    if (!n || n > MAP_ICON_ART_COUNT) return 0;
    if (n == X3 && *mirror) {
        *mirror = 0;
        n = X3_RIGHT;
    }
    return &BANK->art[n - 1];
}

/* One tile row, leftmost pixel in the least significant nibble. */
static u32 line(const Badge* b, int i, u32 mirror) {
    if (!mirror) return b->tiles[i];
    static const s8 flip[9] = {16, 0, -16, 16, 0, -16, 16, 0, -16};
    u32 v = b->tiles[i + flip[i >> 3]];
    v = (v << 16) | (v >> 16);
    v = ((v & 0x00ff00ff) << 8) | ((v >> 8) & 0x00ff00ff);
    return ((v & 0x0f0f0f0f) << 4) | ((v >> 4) & 0x0f0f0f0f);
}

static int count(const u8* u, u32 flags) {
    if (!(flags & 2) || flags & 4) return 1;
    s32 x = (s8)u[11], y = (s8)u[12];
    /* While sliding the game hides team members (flags 0x100). The moving
       leader keeps the count of all three cell slots, including hidden members. */
    if (flags & 8) {
        s32 n = 0;
        for (int i = 0; i < 3; i++) n += MapCell_Get(x, y, i) != 0;
        return n;
    }
    return !(u[1] & 1) && u[8] == 1 ? Cell_CountUnits(x, y) : 1;
}

/* Count lives at the top left, independent of facing. JP inks 5/6 -> black/white. */
static u32 badge(u32 v, int i, s32 n) {
    if (n >= 2 && n <= 3 && i < 8) {
        u32 mask = MARKS[(n - 2) * 8 + i];
        for (int j = 0; j < 32; j += 4) {
            u32 ink = mask >> j & 15;
            if (ink) v = (v & ~(15u << j)) | ((ink == 5 ? 1u : 2u) << j);
        }
    }
    return v;
}

void Icon_Field(u32 uid, void* dst, u32 flags) {
    const u8* u = MAPUNIT(uid);
    u32 mirror = u[9] & 1;
    const Badge* b = lookup(*(const u16*)(u + 2), &mirror);
    u32 slot = *(const u16*)(u + 6);
    if (!b) {
        /* Preserve JP's 4bpp path. A reserved RID has no artwork and must
           never write 4bpp pixels over another unit on the 8bpp field. */
        if (STYLE == 1 && (BG1 & 0x80) && BANK->magic == MAGIC) return;
        Unit_BuildIconTiles(uid, dst, flags);
        if ((u32)dst < 0x06000000) Mem_Copy(3, dst, (void*)(TILES + slot * 16), 288, 32);
        return;
    }
    if (!slot || slot > 712) return;
    int n = count(u, flags);
    volatile u16* out = TILES + slot * 32;
    const u8* colors = b->inks[(u[0] >> 1) & 1];
    for (int i = 0; i < 72; i++) {
        u32 v = badge(line(b, i, mirror), i, n);
        for (int j = 0; j < 4; j++, v >>= 8) *out++ = colors[v & 15] | (colors[(v >> 4) & 15] << 8);
    }
}

/* Row offset when copying a 3x3-tile icon into a 4x4-tile OBJ. */
static int obj_word(int i) {
    return i + (i >= 48 ? 16 : i >= 24 ? 8 : 0);
}

static void load_obj_palette(u32 slot, const u8* colors) {
    volatile u16* pal = (volatile u16*)(0x05000200 + slot * 32);
    for (int i = 1; i < 16; i++) pal[i] = BANK->pal[colors[i]];
}

/* Moving, scattering, and the target popup: each simultaneous sprite gets its
   own OBJ palette, using exactly the inks of its stationary BG counterpart. */
s32 Icon_Obj(u32 uid, volatile u32* dst, u32 flags) {
    const u8* u = MAPUNIT(uid);
    u32 mirror = u[9] & 1;
    const Badge* b = lookup(*(const u16*)(u + 2), &mirror);
    if (!b) {
        Unit_BuildIconTiles(uid, (void*)dst, flags);
        return Unit_GetIconPalette(uid);
    }
    int n = count(u, flags);
    u32 slot = ((u32)dst - 0x06402000) >> 9;
    /* The three target popup sprites start at tiles 0x131 + i * 0x4C. */
    if (flags == 9) slot = slot < 7 ? 0 : slot < 12 ? 1 : 2;
    load_obj_palette(slot, b->inks[(u[0] >> 1) & 1]);
    for (int i = 0; i < 128; i++) dst[i] = 0;
    for (int i = 0; i < 72; i++) dst[obj_word(i)] = badge(line(b, i, mirror), i, n);
    return slot;
}

/* Event VM 14:1B and captures animate independent actors, padded by 4 px
   on all sides for affine rotation. There can be 16, but the field owns
   only OBJ palettes 0..3. Actors 1..3 use their exact colours. All others
   use the same fourth palette, so allocation and deletion cannot recolour
   a neighbour. Inks refer to the shared field palette in encode_map_icons.py. */
static const u8 common[] = {0, 1, 16, 18, 21, 24, 15, 28, 31, 36, 41, 45, 49, 55, 59, 62};
static const u8 nearest[64] = {0,  1,  1,  2,  3, 3, 3,  3,  4,  4,  4,  4,  13, 5,  5,  6,
                               2,  2,  3,  3,  4, 4, 4,  5,  5,  6,  2,  7,  7,  7,  8,  8,
                               7,  3,  5,  3,  9, 4, 4,  2,  10, 10, 10, 11, 10, 11, 2,  3,
                               12, 12, 13, 12, 2, 3, 12, 13, 5,  3,  14, 14, 14, 15, 15, 15};

s32 Icon_Actor(u32 rid, u32 mode, volatile u32* dst) {
    u32 mirror = mode & 1;
    const Badge* b = lookup(rid, &mirror);
    if (!b) {
        Mecha_BuildIconSprite(rid, mode, dst);
        return mode >> 1;
    }
    u32 slot = ((u32)dst - 0x06400000) >> 9;
    if (slot > 3) slot = 3;
    load_obj_palette(slot, slot < 3 ? b->inks[0] : common);
    for (int i = 0; i < 128; i++) dst[i] = 0;
    for (int i = 0; i < 72; i++) {
        u32 v = line(b, i, mirror);
        if (slot == 3) {
            u32 mapped = 0;
            for (int j = 0; j < 32; j += 4, v >>= 4) mapped |= (u32)nearest[b->inks[0][v & 15]] << j;
            v = mapped;
        }
        int pos = obj_word(i) + ((i & 4) ? 28 : 4);
        dst[pos] |= v << 16;
        dst[pos + 8] |= v >> 16;
    }
    return slot;
}
