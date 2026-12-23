/* 金手指 「GP02核弹可用」: how the player's GP02 fires. The scene is the story event's (EV 「所罗门的噩梦」, 0x02081448):
   its sprite 332.bin (animations 1 shoulder the bazooka, 2 flash, 3 / 4 light at the muzzle, 5 the shell, 6 white),
   and, when the pilot is Anavel Gato, the picture 330.bin. Both are drawn mirrored: the player's units face right in
   battle, the story draws the GP02 facing left. The end is that of BtlWepFx_Fire23: the white stays when nobody of the
   side is left to act, else it fades.
   Rides behind the last block of guide.bin (utils/guide.py); Nuke_Fire (nuke.c) loads it to L.NUKE_FX_RAM, the end of
   the battle effects' work area, which this scene (0x10000 bytes from FX_WORK + 0x8000) leaves free. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
typedef int s32;

typedef struct {
    void* data;
    u16 flags, tile, pal;
    s16 x, y;
    u16 timer;
    u8 depth, anim, frame, next, prio, palSlot, pad[24];
} Sprite;
_Static_assert(sizeof(Sprite) == 0x30, "");

u8 BtlAnim_GetSprite(s32 slot);
u8 BtlAnim_GetSubSprite(s32 slot);
s32 BtlDisp_GetChara(s32 slot);
s32 BtlDisp_CountSideMembers(s32 slot);
s32 BtlDisp_GetBattleType(void);
void BtlEfx_HideTeammates(s32 slot);
s32 BtlTask_MoveSprite(s32 sprite, s32 x, s32 y, s32 toX, s32 toY, s32 speed, s32 arg);
s32 BtlTask_IsActive(s32 task);
void BtlS_WaitFrame(void);
void BtlEfx_WaitFrames(s32 n);
void BtlEfx_PlaySpriteAnimOnce(s32 sprite);
void* BtlEfx_LoadFileToWork(u32 to, u32 limit, s32 file);
s32 BtlEfx_LoadBgImage(s32 file, u32 map, s32 x, s32 y, s32 a, s32 b, s32 c, s32 charBase);
s32 BtlEfx_WeaponSe(s32 slot, s32 step);
void BtlScene_RefreshBg(void);
s32 BtlScene_TestFlag2000(s32 slot);
void BtlScene_RefreshGaugeA(s32 a);
void BtlScene_FadeIn(u32 mask, s32 a, s32 b);
s32 Bg1_GetCharBase(void);
u8 Sprite_CreateMain(void* data, s32 x, s32 y, s32 depth, s32 tile, s32 pal);
void Sprite_DeleteMain(s32 sprite);
void Sound_PlaySE(s32 id);
void Mem_Copy(s32 ch, u32 src, u32 dst, u32 size, s32 unit);
void Mem_Fill(s32 ch, u32 value, u32 dst, u32 size, s32 unit);

#define R16(a)      (*(volatile u16*)(a))
#define SPR(h)      (((volatile Sprite*)0x021BBB84)[h])
#define DISPCNT     R16(0x04000000)
#define BLDCNT      R16(0x04000050)
#define BLDY        R16(0x04000054)
#define SCENE_FLAGS (*(volatile u8*)0x0227CC14)
#define FX_WORK     0x0239F590
#define PALETTE     0x05000000
#define PAL_SAVE    (NUKE_FX_RAM - 0x400)
#define BG1_MAP     0x0601E800
#define GATO        13                                          /* and 14 */

static void anim(s32 h, s32 a) {
    SPR(h).anim = a;
    SPR(h).frame = 0;
    SPR(h).timer = 0;
    SPR(h).flags &= ~0x5014;
}

/* Gato's picture for 100 frames, on black: BG1 over the backdrop, the battle scene (BG2 / BG3) off */
static void gato(void) {
    s32 i, a, b;
    Mem_Copy(3, PALETTE, PAL_SAVE, 0x200, 0x20);
    BtlEfx_LoadBgImage(0x330, BG1_MAP, 0, 0, 1, 0, 0, Bg1_GetCharBase());
    for (i = 0; i < 24; i++) {                                  /* mirrored: cells swapped, their H flip toggled */
        volatile u16* m = (volatile u16*)BG1_MAP + i * 32;
        for (a = 0, b = 31; a < b; a++, b--) {
            u16 t = m[a];
            m[a] = m[b] ^ 0x400;
            m[b] = t ^ 0x400;
        }
    }
    R16(PALETTE) = 0;
    DISPCNT &= ~0x0C00;
    BtlScene_RefreshBg();
    Sound_PlaySE(0x79);
    BtlEfx_WaitFrames(100);
    Mem_Fill(3, 0, BG1_MAP, 0x800, 0x20);
    BtlScene_RefreshBg();
    BtlS_WaitFrame();
    Mem_Copy(3, PAL_SAVE, PALETTE, 0x200, 0x20);
    DISPCNT |= 0x0C00;
    BtlEfx_WaitFrames(20);
}

void Nuke_FireScene(s32 slot) {
    s32 n = BtlDisp_CountSideMembers(1), chara = BtlDisp_GetChara(slot), i, h, u;
    s16 px[3], py[3];
    for (i = 0; i < n; i++) {
        u = BtlAnim_GetSprite(i);
        px[i] = u ? SPR(u).x : -1;
        py[i] = u ? SPR(u).y : -1;
    }
    BtlEfx_HideTeammates(slot);
    u = BtlAnim_GetSprite(slot);
    h = BtlTask_MoveSprite(u, SPR(u).x, SPR(u).y, 0x82, 0x5C, 0x10000, 0);
    while (BtlTask_IsActive(h)) BtlS_WaitFrame();

    h = Sprite_CreateMain(BtlEfx_LoadFileToWork(FX_WORK + 0x8000, 0x10000, 0x332), 0xC0, 0x38, 0, 0x180, SPR(u).pal);
    SPR(h).depth = SPR(u).depth;
    SPR(h).prio = 2;
    SPR(h).flags |= 0x20;                                       /* H flip */
    SPR(u).flags &= ~1;
    i = BtlAnim_GetSubSprite(slot);
    if (i) SPR(i).flags &= ~1;
    BtlEfx_WaitFrames(24);
    BtlEfx_WeaponSe(slot, 0);
    anim(h, 1);
    BtlEfx_PlaySpriteAnimOnce(h);
    anim(h, 2);
    BtlEfx_PlaySpriteAnimOnce(h);
    Sound_PlaySE(0x79);
    anim(h, 3);
    BtlEfx_PlaySpriteAnimOnce(h);
    SPR(h).flags &= ~8;
    anim(h, 4);
    if (chara == GATO || chara == GATO + 1) gato();             /* owner's rule: this picture for no other pilot */
    else BtlEfx_WaitFrames(30);
    BtlEfx_WeaponSe(slot, 1);
    anim(h, 5);
    BtlEfx_WaitFrames(70);
    Sound_PlaySE(0x58);
    anim(h, 6);
    BLDCNT = 0xBE;                                              /* everything but BG0 to white */
    for (i = 0; i <= 48; i++) {
        BLDY = i * 22 >> 6;
        BtlS_WaitFrame();
    }
    BtlEfx_WaitFrames(24);

    Sprite_DeleteMain(h);
    for (i = 0; i < n; i++) {
        h = BtlAnim_GetSprite(i);
        if (h) {
            SPR(h).flags |= 1;
            SPR(h).flags &= ~0x5004;
            if (px[i] != -1) {
                SPR(h).x = px[i];
                SPR(h).y = py[i];
            }
        }
        h = BtlAnim_GetSubSprite(i);
        if (h) {
            SPR(h).flags |= 1;
            SPR(h).flags &= ~0x5004;
        }
    }
    BtlS_WaitFrame();
    if (!BtlScene_TestFlag2000(slot)) {
        for (i = 20; i >= 0; i--) {
            BLDY = i * 13 >> 4;
            BtlS_WaitFrame();
        }
    } else if (BtlDisp_GetBattleType() == 2) {
        Mem_Copy(3, PALETTE, 0x021B73B0, 0x200, 0x20);
        Mem_Copy(3, PALETTE + 0x200, 0x021B75B0, 0x200, 0x20);
        BtlScene_FadeIn(0xFFFFFFFF, 1, 0);
    } else {
        BtlScene_RefreshGaugeA(0);
        SCENE_FLAGS |= 8;
    }
    BLDCNT = 0;
}
