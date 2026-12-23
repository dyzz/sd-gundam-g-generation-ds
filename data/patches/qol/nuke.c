/* 金手指 「GP02核弹可用」: the GP02's atomic bazooka (mecha 19..21, weapon slot 2) carries the weapon table's "disabled"
   byte (+04, read only by Unit_CanUseWeapon 0x02010660), so the game never lets anyone fire it. With the cheat on,
   the player's GP02 may. Its weapon animation record was empty as well (the attack scene crashed on it):
   data/zh/files/system/21e.json gives it one, with Divinidad's nuclear missile (fire effect 0x3D); what it shows when
   the player's GP02 fires is nuke_fx.c, which Nuke_Fire loads out of guide.bin. Linked into pool A after the guide's resident part (L.GUIDE_CODE_RAM),
   the cave at QOL_CAVE being full. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef int s32;

s32 Weapon_IsDisabled(u32 mecha, s32 w);
s32 BtlDisp_GetMecha(s32 slot);
void BtlWepFx_Fire3D(s32 slot);
void File_LoadPart(const char* name, u8** cursor, s32 offset, s32 size);

#define C_NUKE      REG8(0x0227E2C8 + 12)                          /* cheat.c CHEAT[12] */
#define DC_StoreRange           ((void (*)(u32, u32))0x020A47EC)   /* ARM code */
#define DC_WaitWriteBufferEmpty ((void (*)(void))0x020A4824)
#define IC_InvalidateRange      ((void (*)(u32, u32))0x020A483C)
#define REG8(a)     (*(volatile u8*)(a))
#define UNIT_ARMY(u) REG8(0x0228F490 + (u) * 0x5E + 9)
#define GP02_FIRST  19
#define GP02_LAST   21
#define GP02_NUKE   2

__attribute__((used)) static s32 Nuke_IsDisabled(u32 mecha, s32 w, u32 uid) {
    if (C_NUKE == 1 && w == GP02_NUKE && mecha >= GP02_FIRST && mecha <= GP02_LAST && UNIT_ARMY(uid) == 0)
        return 0;
    return Weapon_IsDisabled(mecha, w);
}

/* Unit_CanUseWeapon (0x020106DC, was `bl Weapon_IsDisabled`, r0 = mecha, r1 = weapon): r6 is still the unit when
   the weapon costs no tension, as the atomic bazooka does; for one that does, r6 holds the cost and the mecha check
   comes first */
__attribute__((naked)) void Nuke_DisabledHook(void) {
    __asm__ volatile(
        "push {lr}\n"
        "adds r2, r6, #0\n"
        "bl   Nuke_IsDisabled\n"
        "pop  {r1}\n"
        "bx   r1\n");
}

static const char s_nuke_file[] = "guide.bin";
static void nuke_part(s32 off, s32 size) { u8* p = (u8*)NUKE_FX_RAM; File_LoadPart(s_nuke_file, &p, off, size); }

/* the call of fire effect 0x3D (0x02069222, r0 = battle slot; 0..2 are the player's): guide.bin's head names where
   nuke_fx.c lies in the file (utils/guide.py) */
void Nuke_Fire(s32 slot) {
    s32 m = BtlDisp_GetMecha(slot), n;
    if (slot >= 3 || m < GP02_FIRST || m > GP02_LAST) {
        BtlWepFx_Fire3D(slot);
        return;
    }
    nuke_part(0, GUIDE_HEAD);
    n = ((volatile s32*)NUKE_FX_RAM)[NUKE_HEAD_WORD + 1];
    nuke_part(((volatile s32*)NUKE_FX_RAM)[NUKE_HEAD_WORD], n);
    DC_StoreRange(NUKE_FX_RAM, n);
    DC_WaitWriteBufferEmpty();
    IC_InvalidateRange(NUKE_FX_RAM, n);
    ((void (*)(s32))(NUKE_FX_RAM | 1))(slot);                   /* Nuke_FireScene */
}
