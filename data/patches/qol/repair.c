/* More repairs of the original game for SD Gundam G Generation DS (ASGJ), Chinese patch: battle.c's block is full.
   Compiled into pool A (L.REPAIR_CODE_RAM) by build_cave.py. Thumb, ARMv5TE. All editions. Two more, the
   level-up window (Fix_NoteLevels, Fix_StartLevels) and the cancelled confirm screen (Fix_ConfirmInit,
   Fix_ConfirmScene), are in capture.c, whose block had room. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

#define REG8(a)  (*(volatile u8*)(a))

/* game functions (addresses in qol.ld) */
u8 Unit_GetPilot(u8 uid);
u16 Mecha_GetMaxHP(u16 mecha);
s32 Unit_GetX(u8 uid);
s32 Unit_GetY(u8 uid);
s32 Hex_GetDistance(s32 x0, s32 y0, s32 x1, s32 y1);
void Pilot_RefreshMods(s32 onMap, u8 pilot);
s32 Pilot_GetCmdRangeBase(u8 pilot);
signed short Pilot_GetCommandRange(u8 pilot);
s32 MapAI_SelectIDCmdSlot(u8 uid, u8 timing, u8 type);
u8 Pilot_GetIDCmdEffect(u8 pilot, u8 slot, u8 i);
s32 _s32_div_f(s32 a, s32 b);
u8 Pilot_GetStateByScript(u8 pilot);
void MapAI_ChooseTeamWeapons(u8* team, u8* enemies);
u16 Roster_GetMecha(s32 slot);
void Roster_SetMecha(s32 slot, u16 mecha);
void Roster_SetPilot(s32 slot, u8 pilot);
u8 Mecha_GetVariant(u16 mecha);
u16 MechaForm_Get(u16 group, u8 form);
u16 MechaForm_AddVariant(u16 mecha, u8 variant);
void Gallery_RegisterMecha(u16 mecha);

#define FIRST_SIDE  REG8(0x0227DE72)                      /* g_BtlSimHdr: 1 = the player's side acts first */
#define BATTLE_TYPE REG8(0x0227DE73)                      /* 1 normal, 2 indirect */
#define SIM_UID(i)   REG8(0x0227DE74 + (i) * 0x44)        /* g_BtlSim: slots 0-2 the player's side, 3-5 the other */

/* BtlSim_BattleStartRegen, over its test "is slot 3 empty" (indirect attacks): which side regenerates, 0 = slots 0-2.
   The scene of the attackers alone comes first and heals them; in the battle with each target team it is the
   defenders' turn. The original healed slots 3-5 whenever they were filled: right when the player fires, but an enemy
   that fired healed itself once for every target, and the player's team never */
s32 Fix_RegenSide(void) {
    return SIM_UID(3) != 0 && (SIM_UID(0) == 0 || FIRST_SIDE == 1);
}

/* MapAI_ExecuteAttack's first `bl MapAI_ChooseTeamWeapons`: the AI weighs its weapons for the kind of battle the last
   one was. After an indirect attack or the weapon check that is 2, and a normal attack was judged as an indirect one */
void Fix_ChooseWeapons(u8* team, u8* enemies) {
    BATTLE_TYPE = 1;
    MapAI_ChooseTeamWeapons(team, enemies);
}

/* MapAI_TryMapIDCmd_AreaHeal's `bl MapAI_EvalTeamHealIDCmd`: how much HP is left, in %, where the AI weighs an area
   repair. The original counted every unit in the rings of the command range: enemies of the caster too, not the caster's
   own cell or what a ship carries, with the HP as machine number for the maximum HP, and 0 % with nobody there. Count
   whom the command heals, as its effect does: his army on the map, for effect 11 (IDCmdEff_RecoverCommandRange) those
   within the command range without himself, otherwise all of it (IDCmdEff_RecoverArmy). Nobody: 100 %, nothing to
   repair. A carried unit is where its ship is: Unit_GetX / Unit_GetY, not the fields */
typedef struct MapUnit {
    u16 flags, mecha, hp, iconSlot;                       /* flags bit 0: in use */
    u8 mapStat, army, pilot;                              /* mapStat 1: on the map */
    u8 rest[0x53];
} MapUnit;                                                /* 0x5E bytes */
#define MAP_UNITS ((const MapUnit*)0x0228F490)            /* g_MapUnits, 1..0x80 */
#define AI_AREA_HEAL 11
#define EFFECT_HEAL_RANGE 11
s32 Fix_AreaHealRate(u8 uid) {
    u8 pilot = Unit_GetPilot(uid);
    s32 slot = MapAI_SelectIDCmdSlot(uid, 1, AI_AREA_HEAL);
    s32 hp = 0, max = 0, ranged = 0, range, x, y, i;
    const MapUnit *u = MAP_UNITS;
    for (i = 0; i < 8; i++)
        if (Pilot_GetIDCmdEffect(pilot, slot, i) == EFFECT_HEAL_RANGE)
            ranged = 1;
    Pilot_RefreshMods(1, pilot);
    range = (u8)(Pilot_GetCmdRangeBase(pilot) + Pilot_GetCommandRange(pilot));
    x = Unit_GetX(uid);
    y = Unit_GetY(uid);
    for (i = 1; i < 0x81; i++) {
        u++;
        if (!(u->flags & 1) || u->mapStat != 1 || u->army != MAP_UNITS[uid].army)
            continue;
        if (ranged && (i == uid || Hex_GetDistance(x, y, Unit_GetX(i), Unit_GetY(i)) > range))
            continue;
        hp += u->hp;
        max += Mecha_GetMaxHP(u->mecha);
    }
    return max ? _s32_div_f(hp * 100, max) : 100;
}

typedef struct ResultRec {                                /* a pilot's row of a stage's result table */
    u16 chara, state, group, form;
    u8 flag, variant, member, ship;
} ResultRec;

/* Stage_ApplyResultToRoster (r5 = the row): the machine a joining pilot brings, already owned at a lower enhancement
   level, stayed as it was; the original raised a stale value and dropped it. Raise the owned one */
__attribute__((used)) static void result_pilot(s32 slot, u8 pilot, const ResultRec* rec) {
    if (rec->variant > 1 && rec->variant - 1 > Mecha_GetVariant(Roster_GetMecha(slot))) {
        u16 m = MechaForm_AddVariant(MechaForm_Get(rec->group, rec->form), rec->variant - 1);
        Roster_SetMecha(slot, m);
        Gallery_RegisterMecha(m);
    }
    Roster_SetPilot(slot, pilot);
}
__attribute__((naked)) void Fix_ResultPilot(void) {
    __asm__("push {r3, lr}\n adds r2, r5, #0\n bl result_pilot\n pop {r3, pc}");
}

/* The same function, `bl Pilot_GetStateByScript`: a state the stage's script set keeps the row's from counting. The
   opening of SP4A / SP4B / SP4S puts Zabine (26) into the team and nothing takes that back when he deserts, so he stayed
   the player's pilot and met him in SP5 as such, unless the save after the stage was loaded, which drops the script's
   state. Let the row count at once.
   So too when the row keeps the pilot in the team (1, 2), which only settles his place and his joining level: Kincade
   (19) and Tobia (50) after SP4, Harry (58) after 17A. No other script sets a state during a stage that a row of 1 or 2
   contradicts (those of the scene after the stage come after the table) */
#define ZABINE 26
#define STATE_GONE 5
__attribute__((used)) static s32 result_state(u8 pilot, const ResultRec* rec) {
    if (rec->state == 1 || rec->state == 2 || (pilot == ZABINE && rec->state == STATE_GONE))
        return 0;
    return Pilot_GetStateByScript(pilot);
}
__attribute__((naked)) void Fix_ResultState(void) {
    __asm__("push {r3, lr}\n adds r1, r5, #0\n bl result_state\n pop {r3, pc}");
}
