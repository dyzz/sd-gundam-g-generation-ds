/* Battle and map additions for SD Gundam G Generation DS (ASGJ), Chinese patch: START or B skips a
   battle scene, and small repairs of the original game. Compiled into pool A (L.BATTLE_CODE_RAM) by build_cave.py. Thumb, ARMv5TE.
   All editions. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef short s16;
typedef int s32;

#define REG32(a) (*(volatile u32*)(a))
#define REG16(a) (*(volatile u16*)(a))
#define REG8(a)  (*(volatile u8*)(a))

#define PAD_HELD REG16(0x021B6874)
#define PAD_START 0x8
#define PAD_B 0x2

/* game functions (addresses in qol.ld) */
s32 Cell_CountUnits(s32 x, s32 y);
void Map_GetSize(s16* w, s16* h);
s32 Hex_GetDistance(s32 x0, s32 y0, s32 x1, s32 y1);

/* ---------------------------------------------------------------- START or B skips the battle scene
   BtlScene_Run plays one scene; the results stand before it starts, so nothing but the picture is lost. The way out
   is the one of the title's battle demo: every frame of the scene ends in BtlDemo_CheckAbort, which longjmps to the
   demo. Here START or B, held, jumps back to Skip_Scene. Held, not pressed: an indirect attack plays one scene for each
   target. B also hurries the talk before a battle, so it counts only once it has been up in a scene of this attack. The scene ends as with the animation switched off (BtlPre_Main, state 6): the units stand on the plain
   background and the lower screen counts HP, EXP and tension. */
s32 Bios_SetJmp(void* buf) __attribute__((returns_twice));
void Bios_LongJmp(void* buf, s32 v) __attribute__((noreturn));
void BtlScene_Run(s32 mode);
void BtlDemo_CheckAbort(void);
void BtlS_PlayResultAnim(s32 mode);
void BtlBg_ClearState(void);
void BtlS_WaitFrame(void);
void BtlS_RefreshFull(void);
s32 BtlDisp_GetBattleType(void);
void BtlDisp_CopyFromSim(void);
void BtlAnim_FreeAllSprites(void);
void BtlSprAnim_ClearAll(void);
void BtlTask_ClearAll(void);
void BtlScene_InitDispCnt(void);
void BtlScene_InitGraphics(void);
void BtlScene_PlaceUnits(s32 side);
s32 BtlDisp_GetSideBg(s32 side);
void BtlBg_SetupDefault(s32 bg);
void BtlBg_Setup(s32 on);
void BrightFade_OutMain(s32 frames, s32 white, void* cb, void* arg);
void BtlScene_BrightFadeIn(s32 unused, s32 frames, s32 white);
void Sprite_DeleteMain(u8 h);
void BtlMsg_Close(void);
void Task_Clear(s32 slot);
void Fade_ResetFlags(void);
void MsgWin_SetBgTileBase(u16 tile);
void MsgWin_SetObjTileBase(u16 tile);
void Scene_TransOut(s32 type, s32 a, void* cb, void* arg);
void NNS_SndPlayerStopSeqByPlayerNo(s32 player, s32 frames);
void Sound_StopRepeatSE(void);

#define JMPBUF ((void*)0x0227CFE4)        /* g_BtlDemoJmpBuf: the demo runs on the title screen only */
#define VM_PC      REG32(0x0227CD0C)      /* the quotes of a scene go through the event talk window */
#define EV_FLAGS   REG32(0x0227D3C4)
#define EV_SPEAKER REG16(0x0227D3D6)
#define BTLS_FLAGS REG32(0x0227D068)
#define SE_PLAYER 11
#define SPRITES REG32(0x021BD3B4)         /* g_SpriteS[0].activeHead: a new sprite goes to the head of the list */

static u8 s_skip;                         /* the scene may be left */
static u8 s_b;                            /* B has been up during this attack */
static u32 s_pc, s_flags, s_sprites;
static u16 s_speaker;

/* `bl BtlDemo_CheckAbort` in BtlS_WaitFrame */
void Skip_Check(void) {
    u32 held;
    BtlDemo_CheckAbort();
    if (!s_skip)
        return;
    held = PAD_HELD;
    if (!(held & PAD_B))
        s_b = 1;
    if ((held & PAD_START) || ((held & PAD_B) && s_b)) {
        s_skip = 0;
        Bios_LongJmp(JMPBUF, 1);
    }
}

/* the end of a scene plays through: `bl BtlS_PlayResultAnim` and `bl BtlBg_ClearState` at the end of BtlScene_Run */
void Skip_ResultAnim(s32 mode) {
    s_skip = 0;
    BtlS_PlayResultAnim(mode);
}
void Skip_ClearState(void) {
    s_skip = 0;
    BtlBg_ClearState();
}

static void clear_scene(void) {
    BtlAnim_FreeAllSprites();
    BtlSprAnim_ClearAll();
    BtlTask_ClearAll();
    BtlBg_ClearState();
}

/* `bl BtlScene_Run` in the battle and the indirect attack */
static void play_scene(s32 mode) {
    s_pc = VM_PC;
    s_flags = EV_FLAGS;
    s_speaker = EV_SPEAKER;
    s_sprites = SPRITES;
    if (Bios_SetJmp(JMPBUF) == 0) {
        s_skip = 1;
        BtlScene_Run(mode);
        s_skip = 0;
        return;
    }
    Task_Clear(1);                        /* the effects' VBlank tasks work on the stack that is gone */
    Task_Clear(2);
    NNS_SndPlayerStopSeqByPlayerNo(SE_PLAYER, 0);
    Sound_StopRepeatSE();
    Fade_ResetFlags();                    /* a palette fade of an effect (Crossbone X1) would stay on for the map */
    BtlMsg_Close();
    MsgWin_SetBgTileBase(0x10);           /* an ID command's cut-in moves both */
    MsgWin_SetObjTileBase(0x30C);
    VM_PC = s_pc;
    EV_FLAGS = s_flags;
    EV_SPEAKER = s_speaker;
    BrightFade_OutMain(6, 0, 0, 0);
    REG16(0x04000050) = 0;                /* BLDCNT; the windows off */
    REG32(0x04000000) &= ~0xE000;
    clear_scene();
    while (SPRITES && SPRITES != s_sprites)   /* those of the effects and cut-ins */
        Sprite_DeleteMain(SPRITES);
    if (BtlDisp_GetBattleType() == 1 || ((mode & 2) && (BTLS_FLAGS & 0x20))) {
        BtlDisp_CopyFromSim();
        BtlScene_InitGraphics();
        BtlBg_SetupDefault(BtlDisp_GetSideBg(1));
        BtlBg_Setup(1);
        BtlScene_PlaceUnits(1);
        BtlS_RefreshFull();
        BtlS_WaitFrame();
        BtlScene_BrightFadeIn(-1, 6, 0);  /* the lower screen too, if the scene had not opened or was in a white flash */
        BtlS_PlayResultAnim(3);
    }
    Scene_TransOut(2, 0, 0, 0);
    clear_scene();
    BtlS_WaitFrame();
    BtlScene_InitDispCnt();
}

void Skip_Scene(s32 mode) {
    play_scene(mode);
    if (mode != 1 && (mode != 2 || (BTLS_FLAGS & 0x20)))   /* not between the scenes of one indirect attack */
        s_b = 0;
}

/* ---------------------------------------------------------------- repairs of the original game */
s16 Pilot_GetAttackHitBonus(u8 pilot);
s16 Pilot_GetDerived(u8 pilot, s32 i);
#define BATTLE_TYPE REG8(0x0227DE73)      /* g_BtlSimHdr: 1 normal, 2 indirect, set with the teams (BtlCtx_Init) */

/* BtlCalc_HitModDiff's `bl Pilot_GetAttackHitBonus`: the skill 间接攻击命中率 +15% (value 0xB of a pilot) was
   computed and never read */
s32 Fix_AttackHitBonus(u8 pilot) {
    s32 v = Pilot_GetAttackHitBonus(pilot);
    if (BATTLE_TYPE == 2)
        v += Pilot_GetDerived(pilot, 0xB);
    return v;
}

void EvBtlCmd_SetSlotField(u8 field, u8 slot, s32 k, s32 v);
u32 Mecha_GetWeaponName(u16 mecha, u8 weapon);
#define DISP_MECHA(slot) REG16(0x0227DCF0 + (slot) * 0x40)

/* 14:90, field 4 = the weapon an event battle shows: one the unit does not have played stray memory as an animation
   and hung (stage 10SP: Zechs in a Taurus, which has a single weapon) */
void Fix_SetSlotField(u8 field, u8 slot, s32 k, s32 v) {
    if (field == 4 && k > 0 && k <= 5 && Mecha_GetWeaponName(DISP_MECHA(slot), k) == 0)
        k = 0;
    EvBtlCmd_SetSlotField(field, slot, k, v);
}

s32 Unit_GetScatterOffsetX(u8 uid);
s32 Unit_GetScatterOffsetY(u8 uid);
void Unit_SetScatterOffset(u8 uid, s32 x, s32 y);
s32 Terrain_IsPassableAt(s32 x, s32 y);

/* Unit_AnimSlideTeam's first `bl Unit_GetScatterOffsetX`: the cell a pushed-out unit was promised before the attack
   may have been taken since, by the cargo of a destroyed ship; two teams then stood on one cell. Take the free cell
   next to it. */
s32 Fix_ScatterX(u8 uid) {
    s16 w, h;
    s32 x, y, d, bx = -1, by = 0, best = 99, tx = Unit_GetScatterOffsetX(uid), ty = Unit_GetScatterOffsetY(uid);
    if (Cell_CountUnits(tx, ty) != 0) {
        Map_GetSize(&w, &h);
        for (y = 0; y < h; y++)
            for (x = 0; x < w; x++) {
                if (y >= h - (x & 1) || (d = Hex_GetDistance(tx, ty, x, y)) >= best || Cell_CountUnits(x, y) != 0
                    || !Terrain_IsPassableAt(x, y))
                    continue;
                best = d;
                bx = x;
                by = y;
            }
        if (bx >= 0) {
            Unit_SetScatterOffset(uid, bx, by);
            tx = bx;
        }
    }
    return tx;
}
