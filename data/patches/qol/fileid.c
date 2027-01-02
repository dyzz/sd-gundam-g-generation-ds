/* Opening a file by its number: the game names its files "%x.bin" and FS_OpenFile searches the directory for the name,
   entry by entry, each time (a battle opens some 200 files). The directory holds them in name order, so the file's id
   follows from the number. Linked over the 設定 functions (qol.ld .settings). Gate file_id_lookup holds the formula to
   every name of the ROM. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef int s32;

typedef struct FSFileID {
    u32 arc, id;
} FSFileID;
s32 FS_ConvertPathToFileID(FSFileID* out, const u8* name);

#define LAST      0xC4F                 /* the highest number */
#define STG_FILES 101                   /* _STG*.bin stand between the names of a first digit 0..9 and of a..f */

static u32 s_arc;                       /* the ROM archive, as the first search gives it */

/* replaces `bl FS_ConvertPathToFileID` in FS_OpenFile (0x020A2580). For each name length of 1, 2 and 3 digits, count the
   numbers whose name sorts before this one. */
s32 File_Find(FSFileID* out, const u8* name) {
    const u8* p;
    s32 v = 0, bits = 0, id, i, lo, n;
    for (p = name; *p != '.'; p++) {
        u32 d = *p - '0';
        if (d > 9) {
            d = *p - 'a';
            if (d > 5)
                goto search;            /* _STG*.bin, guide.bin, a path, the end of a name without a dot */
            d += 10;
        }
        v = v << 4 | d;
        bits += 4;
        if (bits > 12)
            goto search;
    }
    if (!bits || v > LAST || !s_arc)
        goto search;
    id = v >> (bits - 4) > 9 ? STG_FILES : 0;
    if (v)
        for (i = 4, lo = 0; i <= 12; i += 4) {
            if (i <= bits) {
                n = (v >> (bits - i)) + (i < bits);
            } else {
                n = v << (i - bits);
                if (n > LAST + 1)
                    n = LAST + 1;
            }
            id += n - lo;
            lo = 1 << i;
        }
    out->arc = s_arc;
    out->id = id;
    return 1;
search:
    n = FS_ConvertPathToFileID(out, name);
    if (n)
        s_arc = out->arc;
    return n;
}
