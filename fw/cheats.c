// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Cheat Manager contributors
// Cheat Manager for the Analogue Pocket. It knows no console and has no cheats of its own. A cheat list is a libretro .cht in the folder
// of its console in /Assets/cheats/common; a switch changes that cheat's cheatN_enable line in the list itself, and the core reads the list.
// A console file (docs/console-files.md) is for a core that reads a file of its own (docs/cheat-file.md): it says how the codes look, how the
// games are told apart and which file it is. Every switch then writes that file.
//
// Lists: libretro .cht, and text lists with a name line (#name, [name], "name" or bare) above its codes.
typedef unsigned int u32; typedef unsigned char u8; typedef unsigned short u16;
#define NOINLINE __attribute__((noinline))
enum { READ, GETFILE, OPEN, WRITE };
enum { CREATE = 1, RESIZE = 2 };
#define NOT_MADE 8u
#define KEPT 10u                      // what was written reads back differently
#define NOT_THERE 9u                 // the list on the card is another one now
static u32 saving;                     // the page of the cheats stands there while a save goes on: its list can be moved
#ifdef HOST
#include "cheat_hw_host.h"
#else
#include "cheat_hw.h"
#endif
enum { UP = 1, DOWN = 2, LEFT = 4, RIGHT = 8, A = 16, B = 32, X = 64, Y = 128, SELECT = 1 << 14, START = 1 << 15, NEW = 1 << 20 };     // NEW: another list was picked
#define FILE_SLOT 1u      // the file this program opens
#define LIST_SLOT 10u     // the user's cheat list
#define MAX_CHEATS 2400u
#define LETTERS 256u      // of a text, with the 0 behind it
#define NAME 255u         // letters of a name; 33 when a long list has only long names
#define ROOM 132096u      // bytes for a list: 8 for each code, and the names. plugin/src/fill.rs counts with the same numbers
#define IMG 24576u        // the longest file for a core

// The codes go up from the start and the names down from the end, so a list of few long cheats has as much room as one of many short ones.
// The page of games has no codes: its paths go up from the start.
static union { u8 all[ROOM]; u32 codes[ROOM / 8][2]; } store;
#define names store.all
#define code store.codes
static u32 name_at[MAX_CHEATS + 1]; static u16 first[MAX_CHEATS + 1]; static u8 on[MAX_CHEATS], unknown[MAX_CHEATS];
static u32 ncheats, ncodes, lost, skip, number;   // skip: the cheat did not fit, nor do its codes
static u32 check, moved;              // the sum of the name in a "; game =" line, 0 without one; moved: the choices were another name's
#define PATH 236u
static u8 other[PATH];                 // for a moment
#define id ((u8 *)ids)      // of the game: its code, and in the last word the sum of its file's name, or 0 for any
static u32 ids[4]; static u8 list_name[64], list_path[PATH];     // list_path: after dir
static u32 image[2][IMG / 4], *img = image[0]; // the core's file, and room to build the next one
// In place code[c] says where cheat c's switch is in the list, how long it is, and in the bits from SAVED on what it says there: 1 on, 0 off, 2 neither: a write that
// stopped halfway, or a word that isn't one. That counts as off, and is written again with the next save.
#define SAVED 256u
static u32 path[66];                   // the open / getfile struct: 256 bytes, flags, size
static void notes(const char *a, const char *b, u32 colour); static void seen_now(void), moves(void);
// One APF command to its end: another one before that would change what the first one reads and writes. The Pocket can be slow after a
// write, and can then give an error that is gone a moment later (the PlayStation core's cue reader met the same): tried again, a file also opened again.
NOINLINE static u32 apf(u32 kind, u32 slot, u32 off, volatile void *ram, u32 len) {
    for (u32 n = 0;; n++) {
        u32 t = frame(), said = 0, e, s; seen_now(); command(kind, slot, off, ram, len);
        while ((s = status()) & ST_BUSY) {
            if (saving && !said) moves();
            u32 f = frame() - t;
            if (f > 180 && !said) { said = 1; notes("The SD card is slow. Please wait...", "", 0); seen_now(); }
            if (f > 1800 && said == 1) { said = 2; notes("The SD card doesn't answer.", "Restart this core if this stays.", 1); seen_now(); }
        }
        e = s & 7; if (!e || e == 3 || (kind == OPEN && e == 1) || n == 5) return e;
        pause(12);
        if (n && slot == FILE_SLOT && kind != OPEN) { path[64] = path[65] = 0; command(OPEN, slot, 0, path, 0); while (status() & ST_BUSY) ; }
    }
}
static u32 chunk[64];
static const char *note = "", *note2 = ""; // the message

// ---- the console file
enum { BY_PATTERN, BY_NAME, NO_ID };
static struct {
    u8 name[24], tag[4], file[60], pattern[16], start[16], hint[48], types[32];
    u32 by, opt, a, b, text, max, ends, end[2], in_place;     // in_place: no console file, the switches are in the lists; opt: where the pattern's optional end starts; a, b: hex digits of a code's two numbers
} con;

// ---- screen
#include "screen.h"
static char said[64]; static u32 said_at;    // a line made of parts
static void start_line(void) { said_at = 0; said[0] = 0; }
NOINLINE static void add(const char *t) { while (*t && said_at < sizeof said - 1) said[said_at++] = *t++; said[said_at] = 0; }
NOINLINE static void add_num(u32 v) {
    static const u16 p[] = {10000, 1000, 100, 10, 1}; char d[2] = {0, 0}; int lead = 1;
    for (u32 i = 0; i < 5; i++) { d[0] = '0'; while (v >= p[i]) { v -= p[i]; d[0]++; __asm__ volatile("" : "+r"(v)); } if (d[0] != '0' || !lead || i == 4) { add(d); lead = 0; } }
}

// ---- buttons: newly pressed, up and down repeat
// Every press counts once, and only on the page that was on the screen when it was made. fresh: there is another page, or another question on it, and what was pressed before
// that can be seen is forgotten. A button that is held repeats, but the time in which the program did something else is no part of that: it is counted from the first look after it.
static u32 since, again_in, held, drawn, fresh, new_list, new_size;
NOINLINE static u32 next_button(u32 which) {
    seen_now();
    if (fresh) { while (not_seen()) { } fresh = held = 0; no_presses(); }
    u32 p = press(), f = frame();
    if (p) { if (p & ~which) return 0; next_press(); held = p & 15; drawn = 1; again_in = 20; return p; }
    if (!held || buttons() != held) { held = 0; return 0; }
    if (drawn) { drawn = 0; since = f; }
    if (f - since < again_in) return 0;
    drawn = 1; again_in = 4; return held;
}
NOINLINE static u32 keys(void) {
    move_text(); seen_now();
    u32 size; if (picked(&size) == LIST_SLOT) { new_size = size; new_list = 1; return NEW; }    // APF also tells of the files opened here
    return next_button(~0u);
}

// ---- text
static u32 upper(u32 c) { return c >= 'a' && c <= 'z' ? c - 32 : c; }
static u32 alpha(u32 c) { c = upper(c); return c >= 'A' && c <= 'Z'; }
static u32 digit(u32 c) { return c >= '0' && c <= '9'; }
static int hexval(u32 c) { c = upper(c); return digit(c) ? (int)c - '0' : c >= 'A' && c <= 'F' ? (int)c - 'A' + 10 : -1; }
static u32 has(const u8 *s, const char *w) { while (*w) if (upper(*s++) != (u8)*w++) return 0; return 1; }
static u32 says(const u8 *q) { u32 n = 0; while (q[n] > ' ' && q[n] != '"') n++; return (n == 4 && has(q, "TRUE")) || (n == 1 && *q == '1') ? 1 : (n == 5 && has(q, "FALSE")) || (n == 1 && *q == '0') ? 0 : 2; }     // a switch's value

NOINLINE static void copy(u8 *to, const u8 *s, u32 room) { u32 i = 0; for (; i < room - 1 && s[i]; i++) to[i] = s[i]; for (; i < room; i++) to[i] = 0; }

#define PART IMG                       // bytes at a time: a command takes the card far longer than the bytes do
// ---- reading a slot by lines. The CPU is slow and lists reach 300 KB: a step a byte here counts.
static u32 rd_slot, rd_pos, rd_size, cut, *rd_part; static const u8 *rd_at, *rd_end;       // rd_part: the room for the next image has nothing in it now, so the parts can be large
static void start_reading(u32 slot, u32 size) { rd_part = img == image[0] ? image[1] : image[0]; rd_slot = slot; rd_size = size; rd_pos = cut = 0; rd_at = rd_end = 0; }
// The next part of the file into rd_part: 1, 0 at its end, 2 for an error.
NOINLINE static u32 more(void) {
    if (rd_pos >= rd_size) return 0;       // APF reads whole words inside the file only: the last bytes by its last word
    u32 base = rd_pos, left = rd_size - base, len = left >= PART ? PART : left & ~3u;
    if (!len) { base = rd_size - 4; len = 4; }
    if (apf(READ, rd_slot, base, rd_part, len)) return 2;
    rd_at = (u8 *)rd_part + (rd_pos - base); rd_end = (u8 *)rd_part + len; rd_pos = base + len; return 1;
}
// One line into text, without its end: 1, or 0 after the last one. Of a line longer than text its first part: add_codes then asks for the next one, kept letters
// of the last part before it; else the rest is passed over with the next line.
static u8 text[1024] HIGH; static u32 tlen, terr, line_at;       // line_at: where the line begins in the file; cut: text has only a part, and the line goes on
NOINLINE static u32 line_part(u32 kept) {
    const u8 *at = rd_at, *end = rd_end; u32 c, ended = 0, over = cut; u8 *to = text + (over ? sizeof text - 1 : kept); cut = 0; line_at = rd_pos - (end - at);
    for (;;) {
        if (at == end) {
            u32 r = more(); if (r != 1) { if (r) terr = 1; break; }
            at = rd_at; end = rd_end;
        }
        c = *at++;
        if (c < ' ') { if (c == '\n' || c == '\r') { if (over) { over = 0; to = text; line_at = rd_pos - (end - at); continue; } ended = 1; break; } if (!c) continue; }
        if (to == text + sizeof text - 1) { if (over) continue; at--; cut = 1; break; }
        *to++ = c;
    }
    rd_at = at; if (over) to = text;
    while (!cut && to != text && (to[-1] == ' ' || to[-1] == '\t')) to--;
    *to = 0; tlen = to - text;
    return ended || tlen;
}
static u32 next_line(void) { return line_part(0); }
// ---- the core's file
static const char *doing;              // what a save was at when it failed
static u32 swap(u32 x) { return x << 24 | (x & 0xFF00) << 8 | (x >> 8 & 0xFF00) | x >> 24; }
static const char dir[] = "/Assets/cheats/common/";
static u32 spare;                      // the file saved first, <file>.new: complete whenever the core's own was stopped halfway
NOINLINE static u32 open_name(const u8 *file, u32 flags, u32 size) {
    u8 *d = (u8 *)path; u32 i = 0;
    if (*file != '/') while (dir[i]) { d[i] = dir[i]; i++; }
    const u8 *more = spare && file == con.file ? (const u8 *)".new" : (const u8 *)"";
    while (*file && i < 255) d[i++] = *file++;
    while (*more && i < 255) d[i++] = *more++;
    while (i < 256) d[i++] = 0;
    path[64] = swap(flags); path[65] = swap(size);                    // APF: the path is bytes, these are numbers, its high byte first
    return apf(OPEN, FILE_SLOT, 0, path, 0);
}
static u32 open_file(u32 flags, u32 size) { return open_name(con.file, flags, size); }
#define MAGIC 0x31544843u              // CHT1
static u32 tag(void) { return con.tag[0] | con.tag[1] << 8 | con.tag[2] << 16 | (u32)con.tag[3] << 24; }
static void new_image(void) { for (u32 i = 0; i < 8; i++) img[i] = 0; img[0] = MAGIC; img[1] = tag(); img[2] = 32; img[4] = 32; }
static u32 *game(u32 i) { return img + 8 + (i << 3); }
// The words of a game's name and, after its 32 bytes, its list's path: all up to its codes, if the file is one of ours.
static u32 name_words(const u32 *t) { u32 n = (t[4] - t[7]) >> 2; return !t[7] ? 0 : n > 8 && n <= 8 + PATH / 4 ? n : 8; }
static const u8 *path_of(const u32 *t) { return name_words(t) > 8 ? (const u8 *)(img + (t[7] >> 2) + 8) : (const u8 *)""; }
// The file into img. 0: read, or there was none (empty). Else a file that is there but isn't ours: never overwritten.
static u32 stopped;                    // it looks like a write that stopped: 1, or the size of a file that may never have got its first word
NOINLINE static u32 read_image(void) {
    u32 e = open_file(0, 0);
    if (e == 3) { new_image(); return 0; }
    if (e) { new_image(); return e; }
    u32 there = slot_size(FILE_SLOT);
    if (there < 32) { stopped = 1; new_image(); return 0; }    // shorter than a header
    if (apf(READ, FILE_SLOT, 0, img, 32)) { new_image(); return 101; }
    if (img[0] != MAGIC || img[1] != tag()) { u32 was = img[0]; if (was != MAGIC) stopped = was ? there : 1; new_image(); return was ? 100 : 0; }   // 0: the header is written last
    u32 n = img[4], g = img[3];
    if (n > IMG || n < 32 || n & 3 || img[2] != 32 || g > (n - 32) >> 5) { new_image(); return 100; }
    if (n > there) { new_image(); return 100; }
    if (n > 32 && apf(READ, FILE_SLOT, 32, img + 8, n - 32)) { new_image(); return 101; }
    for (u32 i = 0; i < g; i++) {
        u32 *t = game(i);
        if (t[4] & 3 || t[4] < 32 || t[4] > n || t[5] > (n - t[4]) >> 3 || t[7] & 3 || t[7] > n - 32) { new_image(); return 100; }
    }
    return 0;
}
NOINLINE static u32 write_image(void) {
    static u32 zero[8];
    // The old file's header goes first and the new one's comes last: no valid file in between, whatever stops it.
    u32 n = img[4], e = open_file(0, 0); doing = "clear";
    if (!e && slot_size(FILE_SLOT) >= 32 && !apf(READ, FILE_SLOT, 0, chunk, 32) && (e = apf(WRITE, FILE_SLOT, 0, zero, 32))) return e;
    doing = "create"; if ((e = open_file(CREATE | RESIZE, n)) > 1) return e;
    if (slot_size(FILE_SLOT) != n) return NOT_MADE;                     // APF says created also where it could not
    doing = "write";
    if ((e = apf(WRITE, FILE_SLOT, 0, zero, 32))) return e;
    if (n > 32 && (e = apf(WRITE, FILE_SLOT, 32, img + 8, n - 32))) return e;
    return apf(WRITE, FILE_SLOT, 0, img, 32);
}
// The spare file, then the core's own: whatever stops it (a quit, no power, a card pulled out), one of the two is complete.
NOINLINE static u32 save_image(void) { spare = 1; u32 e = write_image(); spare = 0; return e ? e : write_image(); }
// As read_image; a write that stopped is finished from the spare file.
NOINLINE static u32 load_image(void) {
    stopped = 0; u32 e = read_image(), how = stopped, n; if (!how) return e;
    stopped = 0; spare = 1; n = read_image(); spare = 0;
    if (n && n != 100) return n;       // the card, not the file
    if (!n && !stopped && img[3] && (how == 1 || how == img[4])) return write_image();
    new_image(); return e;
}
static u32 same_id(const u32 *t, u32 len) { for (u32 i = 0; i < len; i++) if (((const u8 *)t)[i] != id[i]) return 0; return 1; }
NOINLINE static u32 find_game(void) { u32 i = 0; while (i < img[3] && !same_id(game(i), 16)) i++; return i; }
static u32 pairs(u32 c) {              // a cheat's codes, with the console's end pair
    u32 n = first[c + 1] - first[c], l = first[c + 1] - 1;
    return n + (con.ends && (code[l][0] != con.end[0] || code[l][1] != con.end[1]));
}
NOINLINE static u32 count_on(void) { u32 n = 0; for (u32 c = 0; c < ncheats; c++) if (on[c] & 1) n += pairs(c); return n; }
// The file again without game k and, with add, the cheats that are on as game id. 0: no room, nothing changed.
NOINLINE static u32 rebuild(u32 k, u32 add) {
    u32 *from = img, *to = from == image[0] ? image[1] : image[0], g = from[3], count = add ? count_on() : 0, m = 0, n, sum = 0;
    for (u32 i = 0; i < g; i++) m += i != k;
    m += count != 0; n = 8 + (m << 3);
    for (u32 i = 0; i < 8; i++) to[i] = from[i];
    u32 *t = to + 8;
    for (u32 i = 0; i < g + 2; i++) {
        if (i == 0 || i == g + 1) {
            if (!count || !i != !!ids[3]) continue;                     // a game told apart by its name goes before those that take any
            u32 len = 0; while (list_path[len]) len++;
            len = len ? (len >> 2) + 1 : 0; if (n + 8 + len + (count << 1) > IMG / 4) return 0;
            for (u32 j = 0; j < 16; j++) ((u8 *)t)[j] = id[j];
            t[7] = n << 2; for (u32 j = 0; j < 32; j++) ((u8 *)(to + n))[j] = j < 31 ? list_name[j] : 0;
            n += 8; for (u32 j = 0; j < len; j++) to[n++] = ((u32 *)list_path)[j]; t[4] = n << 2; t[5] = count;
            for (u32 c = 0; c < ncheats; c++) if (on[c] & 1) {
                u32 j = first[c];
                for (; j < first[c + 1]; j++) { sum += code[j][0] + code[j][1]; to[n++] = code[j][0]; to[n++] = code[j][1]; }
                if (pairs(c) != j - first[c]) { sum += con.end[0] + con.end[1]; to[n++] = con.end[0]; to[n++] = con.end[1]; }
            }
            t[6] = sum; t += 8; continue;
        }
        if (i - 1 == k) continue;
        const u32 *s = from + (i << 3); u32 w = (s[5] << 1), nm = s[7] >> 2, nw = name_words(s);
        if (n + nw + w > IMG / 4) return 0;
        for (u32 j = 0; j < 7; j++) t[j] = s[j];
        t[7] = 0; if (nm) { t[7] = n << 2; for (u32 j = 0; j < nw; j++) to[n++] = from[nm + j]; }
        t[4] = n << 2; for (u32 j = 0; j < w; j++) to[n++] = from[(s[4] >> 2) + j];
        t += 8;
    }
    to[3] = m; to[4] = n << 2; img = to;
    return 1;
}

// ---- ids
static u32 fits(u32 p, u32 c) { return p == 'A' ? alpha(c) : p == '9' ? digit(c) : p == 'X' ? alpha(c) || digit(c) : 0; }
static u32 fixed(u32 p) { return p != 'A' && p != '9' && p != 'X'; }
static u32 separator(u32 c) { return c == '-' || c == '_' || c == ' ' || c == '.'; }
// A game's id at s by the first len characters of the console's pattern, into id. Fixed characters may be missing in s, or be
// another separator; those of the optional end may not.
NOINLINE static u32 read_id_by(const u8 *s, u32 bracket, u32 len) {
    u8 got[16]; u32 i = 0;
    for (; i < len; i++) {
        u32 p = con.pattern[i];
        if (fixed(p)) { got[i] = p; if (*s == p || (i < con.opt && separator(*s))) s++; else if (i >= con.opt) return 0; continue; }
        if (!fits(p, *s)) return 0;
        got[i] = upper(*s++);
    }
    if (alpha(*s) || digit(*s) || (bracket && *s != ']')) return 0;
    for (u32 j = 0; j < 16; j++) id[j] = j < i ? got[j] : 0;
    return 1;
}
static u32 pattern_length(void) { u32 n = 0; while (con.pattern[n]) n++; return n; }
static u32 read_id(const u8 *s, u32 bracket) { return read_id_by(s, bracket, pattern_length()) || read_id_by(s, bracket, con.opt); }
static u32 crc_to(const u8 *s, u32 stop) {      // CRC-32 (zlib's) of the text in lower case
    u32 r = ~0u;
    for (; *s && *s != stop; s++) { r ^= *s >= 'A' && *s <= 'Z' ? *s + 32 : *s; for (u32 k = 0; k < 8; k++) r = r >> 1 ^ (r & 1 ? 0xEDB88320u : 0); }
    return ~r;
}
static u32 crc(const u8 *s) { return crc_to(s, 0); }
// What people see of a list's path: its file name without what is in [ ], the game's code, and without the cheat device unless device is set.
// all_discs: nor " (Disc 1)", because the list is for all discs of the game.
static u32 all_discs;
NOINLINE static void title_of(const u8 *p, u8 *to, u32 room, u32 device) {
    u32 from = 0, end = 0, i;
    for (i = 0; p[i]; i++) { if (p[i] == '/') { from = i + 1; end = 0; } if (p[i] == '.') end = i; }
    if (end <= from) end = i;
    p += from; end -= from;
    for (i = 0; i < room - 1 && i < end && !(i && p[i] == '['); i++) to[i] = p[i] < ' ' || p[i] > '~' ? '?' : p[i];
    while (i && to[i - 1] == ' ') i--;
    static const char *const devices[] = {"(GAMESHARK)", "(GAME BUSTER)", "(XPLODER)", "(ACTION REPLAY)", "(CODE BREAKER)", "(GAME GENIE)"};
    for (u32 d = device ? 6 : 0, j; d < 6; d++) { for (j = 0; devices[d][j]; j++) { } if (i > j && has(to + i - j, devices[d])) { i -= j; break; } }
    while (i && to[i - 1] == ' ') i--;
    if (all_discs) for (u32 j = 0; j + 9 <= i; j++) if (has(to + j, " (DISC ") && to[j + 8] == ')') { i -= 9; for (; j < i; j++) to[j] = to[j + 9]; }
    for (; i < room; i++) to[i] = 0;
}
// The list's file name: what the first page calls the game, and where its id may stand.
NOINLINE static void use_file_name(void) {
    u8 *p = (u8 *)path; u32 from = 0, end = 0, i;
    for (i = 0; i < 64; i++) list_name[i] = 0;
    list_path[0] = 0; if (apf(GETFILE, rd_slot, 0, path, 0)) return;
    p[255] = 0; if (has(p, "/ASSETS/CHEATS/COMMON/")) copy(list_path, p + sizeof dir - 1, PATH);
    for (i = 0; p[i]; i++) { if (p[i] == '/') { from = i + 1; end = 0; } if (p[i] == '.') end = i; }
    title_of(p, list_name, 64, 0); if (end > from) p[end] = 0;
    if (con.by == BY_NAME) { u32 r = crc(p + from); for (i = 0; i < 8; i++) { u32 d = r >> (28 - (i << 2)) & 15; id[i] = d < 10 ? '0' + d : 'A' + d - 10; } }
    if (con.by != BY_PATTERN || id[0]) return;
    u32 digits = 0; for (i = 0; i < con.opt; i++) digits |= con.pattern[i] == '9';
    for (i = from; p[i]; i++) {        // letters alone could be any word: only in [ ]
        u32 last = i == from ? ' ' : p[i - 1];
        if (!(alpha(last) || digit(last)) && (digits || last == '[') && read_id(p + i, !digits)) return;
    }
    for (i = 0; i < 16; i++) id[i] = 0;
}

// ---- the user's list
static u32 names_end(void) { return ncheats ? name_at[ncheats - 1] : ROOM; }
NOINLINE static void set_name(const u8 *s, u32 len) {
    u32 at = names_end(), left = at - (ncodes << 3), after = MAX_CHEATS - ncheats, most = left < (after << 5) + (after << 3) + (after << 1) + 222 ? 33 : NAME;      // so that every cheat after it has room for 33 letters and a code
    if (most >= left) most = left - 1;           // the name came after the codes, and these left little
    if (len > most) len = most;
    names[--at] = 0;
    while (len) { u8 c = s[--len]; names[--at] = c < ' ' || c > '~' ? '?' : c; }
    name_at[ncheats] = at;
}
NOINLINE static void new_cheat(const u8 *s, u32 len) {
    if (ncheats && first[ncheats - 1] == ncodes) ncheats--;            // a name without codes: a heading or a note
    skip = ncheats == MAX_CHEATS || names_end() < (ncodes << 3) + 42;        // 33 letters, a 0 and a code
    if (skip) { lost = 1; return; }
    set_name(s, len); on[ncheats] = unknown[ncheats] = 0; first[ncheats++] = ncodes; first[ncheats] = ncodes;
}
static u32 blank(u32 c) { return c == '?' || c == 'x' || c == 'X' || c == '_'; }    // a value the user must fill in
// One number of n digits at *s into *v. 0: not one. 1: a number, 2: with blanks.
NOINLINE static u32 number_at(const u8 **s, u32 n, u32 *v) {
    u32 x = 0, r = 1;
    while (n) {
        int h = hexval(**s);
        if (h < 0) { if (blank(**s)) { r = 2; h = 0; } else if (**s == '-' && x) { (*s)++; continue; } else return 0; }
        x = x << 4 | (u32)h; (*s)++; n--;
    }
    *v = x; return r;
}
static u32 check_of(const u8 *s) { u32 h = 0; while (*s) h = (h << 5) + h + *s++; return h; }       // of a file name: the name check
static u32 between(u32 c) { return c == ' ' || c == '\t' || c == ':' || c == '+' || c == '-'; }
// One code at *s: 0 none, 1 a code, 2 one this core can't take.
NOINLINE static u32 code_at(const u8 **s, u32 *v) {
    const u8 *p = *s; u32 r, q = 1;
    v[0] = v[1] = 0;
    if (con.text) {
        u32 n = 0;
        for (; alpha(*p) || digit(*p) || *p == '-' || *p == '?'; p++) { if (*p == '-') continue; if (n == 8) return 0; if (*p == '?') q = 2; v[n >> 2] |= upper(*p) << ((n & 3) << 3); n++; }
        *s = p; return n ? q : 0;
    }
    if (hexval(*p) < 0 || !(r = number_at(&p, con.a, v))) return 0;
    if (con.b) { while (between(*p)) p++; if (!(q = number_at(&p, con.b, v + 1))) return 0; }
    if (hexval(*p) >= 0 || alpha(*p)) return 0;
    u32 top = con.a > 1 ? v[0] >> ((con.a - 2) << 2) & 255 : 0;
    *s = p; return r == 2 || q == 2 ? 3 : !(con.types[top >> 3] >> (top & 7) & 1) ? 2 : 1;     // 2: a type the core doesn't have, 3: a value left open
}
// Every code of s, in text; how many. on: s goes on in the line's next part.
NOINLINE static u32 add_codes(const u8 *s, u32 on) {
    u32 n = 0, v[2], r;
    for (;;) {
        while (*s && !(alpha(*s) || digit(*s) || *s == '?')) s++;
        if (on && s > text + sizeof text - 44) {         // a code could be cut here
            for (r = 0; (text[r] = *s); r++) s++;
            cut = 0; line_part(r); on = cut; s = text;
            for (r = 0; text[r]; r++) if (text[r] == '"') { text[r] = 0; on = 0; break; }
            continue;
        }
        if (!*s) return n;
        if (!(r = code_at(&s, v))) {                                    // not this console's: the cheat can't be used
            if (n && !skip) unknown[ncheats - 1] |= 1;
            return n;
        }
        if (!ncheats) new_cheat((const u8 *)"Cheat", 5);
        if (skip) return n;
        if ((ncodes << 3) + 8 > name_at[ncheats - 1]) { lost = 1; unknown[ncheats - 1] |= 1; return n + 1; }
        unknown[ncheats - 1] |= r - 1;
        code[ncodes][0] = v[0]; code[ncodes++][1] = v[1]; first[ncheats] = ncodes; n++;
    }
}
NOINLINE static void parse_line(u8 *s, u32 len) {
    while (*s == ' ' || *s == '\t' || *s >= 0x80) { s++; len--; }
    if (!len) return;
    u8 *q = s, *w = 0; u32 no = 1;
    if (has(s, "CHEAT")) {                // libretro: cheatN_desc / _code / _enable = value
        for (q += 5; digit(*q); q++) no = (no << 3) + no + no + *q;
        if (*q == 's' && q == s + 5) return;                              // cheats = N
        if (*q == '_' && no != 1) { w = q + 1; while (*q && *q != '=') q++; if (*q) q++; while (*q && (*q <= ' ' || *q == '"')) q++; }
    }
    if (con.in_place) {                   // a cheat is what a list has a number for; its codes are the core's business.
        if (!w) return;
        u32 kind = has(w, "DESC") ? 1 : has(w, "CODE") ? 2 : has(w, "ENABLE") ? 3 : 0, n = 0; u8 *is = w;
        if (no != number) { number = no; new_cheat((const u8 *)"Cheat", 5); if (!skip) { code[ncodes][1] = 0; first[ncheats] = ++ncodes; unknown[ncheats - 1] = 8; } }
        if (skip) return;
        while (q[n] && q[n] != '"') n++;
        if (kind == 1) { ncheats--; set_name(q, n); ncheats++; }
        if (kind == 2 && !n) { ncheats--; ncodes--; skip = 1; }         // a heading
        n = 0; while (*is && *is != '=') is++;
        if (kind == 3) {
            while (q[n] > ' ' && q[n] != '"') n++;
            u32 is_on = says(q) * SAVED;
            q += n; if (*q == '"') q++;
            if (q - is <= 200 && q - is > 1) { code[ncheats - 1][0] = line_at + (is - text); code[ncheats - 1][1] = is_on | (q - is); unknown[ncheats - 1] = 0; }
        }
        return;
    }
    if (w) {
        u32 n = 0, r; while (q[n] && q[n] != '"') n++;
        u32 desc = has(w, "DESC"), codes = has(w, "CODE");
        if ((desc || codes) && no != number) { number = no; new_cheat((const u8 *)"Cheat", 5); }   // either may come first
        if (desc && !skip) { ncheats--; set_name(q, n); ncheats++; }
        if (codes) { r = cut && !q[n]; q[n] = 0; add_codes(q, r); }
        return;
    }
    if (*s == ';') {                      // a remark; "; game = name": only for the game started from that file (docs/cheat-file.md)
        do s++; while (*s == ' ');
        if (!has(s, "GAME") || con.by != BY_PATTERN || pattern_length() > 11) return;
        s += 4; while (*s == ' ') s++;
        if (*s++ != '=') return;
        while (*s == ' ') s++;
        check = check_of(s); return;
    }
    if (s[0] == '/' && s[1] == '/') return;
    u32 v[2], quoted = *s == '#' || *s == '[' || *s == '"' || *s == '*'; const u8 *p = s;
    if (!quoted && code_at(&p, v)) { add_codes(s, cut); return; }
    if (con.by == BY_PATTERN && *s == '[' && read_id(s + 1, 1)) return;
    while (*s == '#' || *s == '[' || *s == '"' || *s == '*' || *s == ' ') { s++; len--; }
    while (len && (s[len - 1] == ']' || s[len - 1] == '"')) len--;
    if (len) new_cheat(s, len);
}
NOINLINE static u32 load_list(u32 slot, u32 size) {
    ncheats = ncodes = lost = skip = number = terr = check = 0; for (u32 i = 0; i < 16; i++) id[i] = 0;
    if (size < 4) return 0;
    start_reading(slot, size);
    while (next_line()) parse_line(text, tlen);
    if (ncheats && first[ncheats - 1] == ncodes) ncheats--;
    if (!con.in_place) for (u32 c = 0; c < ncheats; c++) if (pairs(c) > con.max) unknown[c] |= 4;       // alone too much for the core
    if (terr) return 1;
    use_file_name();
    return 0;
}
// ---- in place. The = and the value of a cheatN_enable line give way to as many characters: "= false" and "=  true", "= true" and "=false". So nothing
// else in the list moves. A write that stops halfway can leave a mixture, like "= tralse": that is off, here and for the plugin.
static const char games_file[] = "games.txt", copies_file[] = "copies.txt";
static u32 now_there;                    // after patch: what the switch says there now; 3: what it said before
NOINLINE static u32 patch(u32 at, u32 len, const u8 *now, const u8 *new) {       // len bytes of the open file, if they are what now says
    u32 size = slot_size(FILE_SLOT), base = at & ~3u, n = (at + len - base + 3) & ~3u, e, i, good = 1; u8 *c; now_there = 3;
    if (n > size || at > size - len) return NOT_THERE;
    if (base + n > size) base = size - n < at ? size - n : at;                // whole words, inside the file
    doing = "read"; if ((e = apf(READ, FILE_SLOT, base, chunk, n))) return e;
    c = (u8 *)chunk + (at - base);
    for (i = 0; i < len; i++) { if (now ? c[i] != now[i] : i ? 0 : c[i] != '=') return NOT_THERE; }
    for (i = 0; i < len; i++) c[i] = new[i];
    doing = "write"; e = apf(WRITE, FILE_SLOT, base, chunk, n);
    if ((i = apf(READ, FILE_SLOT, base, chunk, n))) { if (e) return e; e = i; doing = "check"; for (i = 0; i < len; i++) c[i] = new[i]; }      // written, for all it knows
    for (i = 0; i < len; i++) if (c[i] != new[i]) good = 0;
    c[len] = 0; for (i = 1; c[i] == ' ' || c[i] == '"'; i++) { }
    now_there = says(c + i); return doing[0] == 'c' ? e : good ? 0 : e ? e : KEPT;
}
// The list's mark in games.txt, for the page of games only: whether it has cheats on.
NOINLINE static void mark_list(const u8 *list, u32 to) {
    u32 i; if (open_name((const u8 *)games_file, 0, 0)) return;
    start_reading(FILE_SLOT, slot_size(FILE_SLOT));
    while (next_line()) {
        if (saving) moves();
        for (i = 0; list[i] && text[i] == list[i]; i++) { }
        if (list[i] || text[i] != '|') continue;
        u8 old = text[i + 1], new = to ? '*' : '-'; if (old != new && old) patch(line_at + i + 1, 1, &old, &new);
        return;
    }
}
static void old_choices(void); static u32 count_on(void);
// The switches that changed, into the list. After it the cheats are on that are on there, also when it failed.
NOINLINE static u32 save_list(void) {
    u8 *now = other; u32 e; const char *at;
    doing = "open"; e = open_name(list_path, 0, 0);
    for (u32 c = 0; c < ncheats && !e; c++) {
        if (on[c] == code[c][1] >> 8) continue;
        u32 len = code[c][1] & 255; const char *v = on[c] ? len > 4 ? "true" : "1" : len > 5 ? "false" : "0"; u32 n = 0, i; while (v[n]) n++;
        for (i = 0; i < len; i++) now[i] = i ? i + n < len ? ' ' : (u8)v[i + n - len] : '=';
        e = patch(code[c][0], len, 0, now);
        if (now_there < 3) code[c][1] = len | now_there << 8;
    }
    old_choices(); at = doing; mark_list(list_path, count_on()); doing = at; return e;
}
// Switch on what the core's file has for this game: a cheat whose codes are all there, in a row.
NOINLINE static void old_choices(void) {
    if (con.in_place) { for (u32 c = 0; c < ncheats; c++) on[c] = code[c][1] >> 8 & 1; return; }
    u32 k = find_game(); if (k == img[3]) return;
    u32 *t = game(k), n = t[5], from = 0; const u32 *w = img + (t[4] >> 2);
    for (u32 c = 0; c < ncheats && from < n; c++) {                     // saved in the list's own order
        u32 len = first[c + 1] - first[c], i = 0;
        if (unknown[c] || len > n - from) continue;
        while (i < len && w[(from + i) << 1] == code[first[c] + i][0] && w[((from + i) << 1) + 1] == code[first[c] + i][1]) i++;
        if (i == len) { on[c] |= 1; from += pairs(c); }
    }
}

// ---- one list for several copies of a game
// The core's file has one entry that is for any copy when all of them have the same cheats on, else one for each copy that has some. on[c] while this works: 1 on for the copy at hand, 64 for every copy, 128 on the page.
#define COPIES 24u
static u32 sums[COPIES], ncopies, at_copy, discs;       // of the copies' names; 0: the game has one file; at_copy: whose cheats the page has, from 1, or 0: all copies; discs: the game has several, each with a code of its own, so only an entry with a name is for all of them
NOINLINE static u32 same(const u8 *a, const u8 *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
NOINLINE static u32 mine(const u32 *t) { return same_id(t, 12); }
NOINLINE static void load_copy(u32 i) {
    for (u32 c = 0; c < ncheats; c++) on[c] &= 192;
    ids[3] = sums[i]; if (find_game() == img[3]) ids[3] = 0;
    old_choices(); ids[3] = sums[i];
}
NOINLINE static void every_copy(void) {
    u32 i, c; for (c = 0; c < ncheats; c++) on[c] = on[c] ? 192 : 64;
    for (i = 0; i < ncopies; i++) { load_copy(i); for (c = 0; c < ncheats; c++) if (!(on[c] & 1)) on[c] &= 128; }
}
NOINLINE static void this_copy(u32 bit) { for (u32 c = 0; c < ncheats; c++) on[c] = on[c] >> bit & 1; ids[3] = at_copy ? sums[at_copy - 1] : 0; }
static void choices(void) { if (!ncopies) old_choices(); else if (at_copy) load_copy(at_copy - 1); else { every_copy(); this_copy(6); } }
// 0: good; 1: no room; 2: too many cheats for one of the copies. A change for all copies is only that cheat's: what else a copy has on stays.
NOINLINE static u32 save_copies(void) {
    u32 i, j, c, n = 0, e = 0, *t, *a = 0;
    for (i = 0; i < img[3]; i++) n |= mine(game(i)) && game(i)[3];
    if (!at_copy && !n && !discs) return !rebuild(find_game(), 1);
    every_copy();
    for (i = 0; i < ncopies && !e; i++) {
        load_copy(i);
        for (c = 0; c < ncheats; c++) { u32 u = on[c]; if (at_copy ? i == at_copy - 1 : (u >> 7) != (u >> 6 & 1)) on[c] = (u & 192) | u >> 7; }
        if (count_on() > con.max) e = 2; else e = !rebuild(find_game(), 1);
    }
    if (e) { this_copy(7); load_image(); return e; }
    for (i = 0; i < img[3]; ) {
        t = game(i); for (j = 0; j < ncopies && t[3] != sums[j]; j++) { }
        if (mine(t) && j == ncopies) rebuild(i, 0); else i++;      // for any copy, or one that is gone
    }
    for (n = i = 0; i < img[3]; i++) {
        t = game(i); if (!mine(t)) continue;
        if (!n++) a = t;
        if (t[5] != a[5]) e = 1; else for (j = 0; j < t[5] << 1; j++) e |= img[(t[4] >> 2) + j] != img[(a[4] >> 2) + j];
    }
    if (n == ncopies && !e && !discs) {
        load_copy(0); for (i = 0; i < img[3]; ) if (mine(game(i))) rebuild(i, 0); else i++;
        ids[3] = 0; rebuild(img[3], 1);
    }
    this_copy(7); return 0;
}

// ---- the console file
NOINLINE static u32 dec(const u8 *s) { u32 v = 0; while (digit(*s) && v < 10000) v = (v << 3) + v + v + *s++ - '0'; return v; }
NOINLINE static u32 load_console(u32 size) {
    static u8 none[8]; u32 i, e = 0;
    u8 *c = (u8 *)&con; for (i = 0; i < sizeof con; i++) c[i] = 0;
    con.max = 64; terr = 0; con.by = 3; for (i = 0; i < 32; i++) con.types[i] = 255;
    if (size < 4 || size > 4096) return 1;
    start_reading(FILE_SLOT, size);
    while (next_line()) {
        u8 *s = text, *v = text;
        while (*s == ' ' || *s == '\t' || *s >= 0x80) s++;
        if (!*s || *s == '#' || *s == ';') continue;
        while (*v && *v != '=') v++;
        if (*v) v++;
        else v = none;
        while (*v == ' ' || *v == '\t') v++;
        if (has(s, "NAME")) copy(con.name, v, 24);
        else if (has(s, "TAG")) { u32 end = 0; for (i = 0; i < 4; i++) { end |= !v[i]; con.tag[i] = end ? 0 : v[i]; } if (!end && v[4]) e = 1; }
        else if (has(s, "FILE")) {
            copy(con.file, v, 60); for (i = 0; v[i]; i++) if (!(alpha(v[i]) || digit(v[i]) || (i && separator(v[i])))) e = 1;    // in our own folder only
            if (i < 5 || i > 59 || !has(v + i - 4, ".BIN")) e = 1;
        }
        else if (has(s, "MAX")) con.max = dec(v);
        else if (has(s, "TYPES")) {
            for (i = 0; i < 32; i++) con.types[i] = 0;
            while (*v) {
                u32 a, b; const u8 *p = v; if (!number_at(&p, 2, &a)) { e = 1; break; }
                b = a; if (*p == '-') { p++; if (!number_at(&p, 2, &b)) { e = 1; break; } }
                for (; a <= b; a++) con.types[a >> 3] |= 1 << (a & 7);
                v += p - v; while (*v == ' ' || *v == ',') v++;
            }
        }
        else if (has(s, "CODE")) { if (has(v, "TEXT")) con.text = 1; else { con.a = dec(v); while (digit(*v)) v++; if (*v == '+') con.b = dec(v + 1); else if (*v) e = 1; } }
        else if (has(s, "END")) { const u8 *p = v; con.ends = 1; if (!number_at(&p, 8, con.end)) e = 1; while (*p == ' ') p++; if (!number_at(&p, 8, con.end + 1)) e = 1; }
        else if (has(s, "START")) copy(con.start, v, 16);
        else if (has(s, "HINT")) copy(con.hint, v, 48);
        else if (has(s, "ID")) {
            if (has(v, "FILENAME")) con.by = BY_NAME;
            else if (has(v, "NONE")) con.by = NO_ID;
            else {
                u32 n = 0; con.by = BY_PATTERN; con.opt = 99;
                for (i = 0; v[i]; i++) {
                    if (v[i] == '(' && con.opt == 99 && n) con.opt = n;
                    else if (v[i] == ')' && con.opt < n && !v[i + 1]) break;
                    else if (n < 15 && (alpha(v[i]) || digit(v[i]) || separator(v[i]))) con.pattern[n++] = v[i];
                    else e = 1;
                }
                if (con.opt == 99) con.opt = n; else if (v[i] != ')') e = 1;
                if (!n || fixed(con.pattern[0])) e = 1;
            }
        }
    }
    for (i = 0; con.start[i]; i++) if (con.start[i] != con.pattern[i] && !fits(con.pattern[i], con.start[i])) e = 1;
    if (e || terr || !con.name[0] || !con.tag[0] || !con.file[0] || con.by == 3 || !con.max || con.max > 1000 || (!con.text && (!con.a || con.a > 8 || con.b > 8))) { con.name[0] = 0; return 1; }
    return 0;
}

static const char all_off[] = "X Turn All Off    B Keep", all_off_q[] = "Turn all cheats of this game off?";
// ---- pages. What went wrong: a few large words, and two small lines that say what to do
static const char *title = "", *why = "", *why2 = "";
static const char how[] = "Add a cheat list";
enum {PICK, ADD, MOVE, INSTALL, OLD, CHECK, PLUGIN};     // which steps make it right (help_page)
static u32 steps, ngames;                 // ngames: how many the first page shows
static void wrong(const char *t, const char *a, const char *b, u32 n) { title = t; why = a; why2 = b; steps = n; }
// The card gave an error: what is on it is not known, so nothing is written.
NOINLINE static void about(const char *file, const char *what) { start_line(); add(file); add(what); }
NOINLINE static u32 card_error(const char *file, u32 e) {
    about(file, e == 4 ? " is refused by the Pocket" : " couldn't be read"); add(" (error "); add_num(e); add(").");
    if (e == 4) wrong("Can't open this file", said, "Nothing on the card was changed.", MOVE); else wrong("SD card error", said, "Nothing on the card was changed.", CHECK);
    return 1;
}
// ---- the platforms on the first page, in its order: which folder, and the name people see. The folder has the platform's name on the card (gbc); what the Pocket
// calls it (Game Boy Color) no core can look up, so the plugin writes it in games.txt.
static struct { u32 folder; u8 name[24]; } platform[TAGS];
NOINLINE static void platform_name(const u8 *p, u8 *to, u32 room) {      // of a path (after dir): the name, else the folder
    u32 i, r = crc_to(p, '/');
    for (i = 0; i < TAGS; i++) if (platform[i].folder == r && platform[i].name[0]) { copy(to, platform[i].name, 24); return; }
    copy(to, p, room); for (i = 0; to[i]; i++) if (to[i] == '/') to[i] = 0;
}
// The console of the list at p (after dir; its first folder names the console file) and that console's file. 0, or 1 with what is wrong.
NOINLINE static u32 find_console(const u8 *p) {
    static u8 file[80]; u32 n = 0, len;
    wrong("Wrong folder", "This list isn't in the folder of a platform, like", "Assets/cheats/common/playstation.", MOVE);
    if (has(p, "HOW TO ADD")) { wrong(how, "More in HOW-TO-ADD-CHEATS.txt, on the SD card", "in Assets/cheats/common.", PLUGIN); return 1; }
    while (n < 70 && p[n] && p[n] != '/') { file[n] = p[n]; n++; }
    if (p[n] != '/') return 1;
    len = n; static const char end[] = ".system"; for (u32 i = 0; i < 8; i++) file[n + i] = end[i];
    if ((n = open_name(file, 0, 0)) == 3) {     // there is none: its core reads the lists
        u8 *c = (u8 *)&con; for (u32 i = 0; i < sizeof con; i++) c[i] = 0;
        con.by = NO_ID; con.in_place = 1; con.max = MAX_CHEATS; file[len] = 0; platform_name(file, con.name, 24);
        new_image(); title = ""; return 0;
    }
    if (n) return card_error((const char *)file, n);
    about((const char *)file, " has an error."); wrong("Can't use this platform", said, "Reinstall the game core and try again.", INSTALL); if (load_console(slot_size(FILE_SLOT))) return terr ? card_error((const char *)file, 2) : 1;
    about((const char *)con.file, " is damaged or wasn't made by"); wrong("Can't save cheats", said, "Cheat Manager. It is in Assets/cheats/common.", OLD); if ((n = load_image())) return n == 100 ? 1 : card_error((const char *)con.file, n);
    title = ""; return 0;
}
NOINLINE static void plain(void) { no_pill(); bar(0, 0); }
NOINLINE static void empty(u32 from) { for (; from < LARGE_LINES; from++) line(from, STR(""), 0); }
NOINLINE static void busy_page(void) { plain(); lift(10); for (u32 i = 0; i < LARGE_LINES; i++) line(i, STR(i == 4 ? "              Reading..." : ""), i == 3 || i == 4 ? GREY_TEXT : 0);
    notes("", "", 0); bottom(""); }
// Without a game: what is wrong, if anything, and how to get lists.
#define HELP 20u                         // the points from one step to the next
// A line of a help page: the title large, the steps small, wherever they are.
NOINLINE static void put(u32 n, const char *s, u32 y, u32 small) { (void)n; record(n, STR(s)); wipe(); draw_text(STR(s), 0, 0, 0, small); show(y, small ? BAND / 2 : BAND); }
NOINLINE static void help_page(void) {
    static char back[] = "4. Put the card back and start Cheat Manager.";
    static const char *const say[] = {"", "1.\x7f\x7f Turn off the Pocket.", "2. Put its SD card in a PC.", back, "4. Put the card back and load the list again.", "3. Get a supported game core.",
        "1.\x7f\x7f Press the Analogue button.", "2. Open Core Settings.", "3. Choose Load Cheat File.", "3. Put another cheat list (.cht) on it.", "3. Run the plugin \"Update Cheat Files\", or move the",
        "3. Reinstall the game core.", "3. Move the old file away.", "1.\x7f\x7f Start Cheat Manager again.", "2. Still there? Check the SD card on a PC.", "4. In Pocket Sync or pupdate, run the plugin", "\x7f\x7f   \"Update Cheat Files\".", "\x7f\x7f   list to the folder of its platform."};
    static const u8 step[][6] = {{6, 7, 8}, {1, 2, 9, 4}, {1, 2, 10, 17, 4}, {1, 2, 11, 3}, {1, 2, 12, 3}, {13, 14}, {1, 2, 5, 15, 16, 3}};      // in the order of the enum
    fresh = 1; u32 bad = title[0] != 0, set = bad ? steps : PLUGIN, y = 113, n = 0;
    small_rows = 0; place(HELP, TEXT_X, 1); for (u32 i = 1; i < LINES; i++) record(i, STR(""));
    put(0, bad ? title : "No cheats found", 2, 0); back[0] = set == PLUGIN ? '5' : '4';
    while (n < 6 && step[set][n]) { n++; y -= HELP / 2; }       // the steps in the middle between the title and the message
    if (n > 4) y += 3;                   // a step of two lines
    for (u32 i = 0; i < n; i++) { if (step[set][i] > 15) y -= 6; put(i + 1, say[step[set][i]], y, 1); y += HELP; }      // the plugin's name is close to its step
    if (bad) notes(why, why2, steps == PLUGIN ? BLUE : RED);
    else notes("Cheats need a game core that supports Cheat Manager.", "Own .cht files go in Assets/cheats/common/<platform>.", BLUE);
    bottom(bad && steps == CHECK ? ngames ? "A Try Again   B Back" : "A Try Again" : bad && ngames ? "B Back" : "");
}
static const char saved[] = "Saved.";
static char fault[64];
NOINLINE static void result(u32 e) {      // of a save, as the message
    note = saved; note2 = ""; if (!e) return;
    start_line(); add("Not saved: "); note2 = "Try again. If it stays, check the card on a PC.";
    if (e == NOT_THERE) { add("this list has changed."); note2 = "Open it again."; }
    else if (e == 3) { add("this list is no longer there."); note2 = "Pick it again with Load Cheat File."; }
    else {
        if (e == 4) { add("the Pocket refuses its name or place"); note2 = "Run the plugin \"Update Cheat Files\"."; }
        else if (e == NOT_MADE) { add("the SD card may be full"); note2 = "Make room on it, then try again."; }
        else add(e == KEPT ? "the SD card saved it wrong" : "the SD card gave an error");
        add(" ("); add(doing); add(" "); add_num(e); add(").");
    }
    for (u32 i = 0; i < sizeof fault; i++) fault[i] = said[i];
    note = fault;
}
// The game's id with an arrow above and under the letter that changes.
NOINLINE static void show_id(const u8 *of, u32 len, u32 pos) {
    static const u32 up[] = {0x01000000, 0x03800000, 0x07C00000, 0x0FE00000, 0x1FF00000}, down[] = {0x1FF00000, 0x0FE00000, 0x07C00000, 0x03800000, 0x01000000};
    u32 x = TEXT_X + 1;
    for (u32 part = 0; part < 3; part++) {
        wipe();
        for (u32 i = 0; i < len; i++) {
            u32 c = letter(of[i] == ' ' ? '_' : of[i]), at = x + (i << 4);
            if (part == 1) draw_rows(at + ((17 - large_step[c]) >> 1), 21 - LARGE_BASE, large_font[c], LARGE_ROWS);
            else if (i == pos) draw_rows(at, part ? 2 : 18, part ? down : up, 5);
        }
        show(58 + (part << 5) - (part << 2), 26); forget(2 + part);
    }
#ifdef HOST
    { u8 t[17]; for (u32 i = 0; i < len; i++) t[i] = of[i] == ' ' ? '_' : of[i]; t[len] = 0; record(3, t); }
#endif
}
static u8 here[PATH];                  // any path in the open folder; empty: the consoles
static void leave_page(const char *what);
// Enter the game's id by the console's pattern. 1 = done, 0 = back.
NOINLINE static u32 enter_id(void) {
    static u8 last[16], of[16]; u32 pos = 0, len = pattern_length(), i, new = 0;     // ' ' in the optional end: none
    for (i = 0; i < 16; i++) new |= of[i] != con.pattern[i];
    if (new) for (i = 0; i < 16; i++) { of[i] = con.pattern[i]; last[i] = fixed(of[i]) ? of[i] : con.start[i] ? con.start[i] : i >= con.opt ? ' ' : of[i] == 'A' ? 'A' : '0'; }
    plain(); lift(0); empty(1);
    line(0, STR("Which game?"), GREY_TEXT); line(6, list_name, GREY_TEXT);
    notes("Enter the code from the game's disc, card or box.", (const char *)con.hint, 0); bottom("Up/Down Change   Left/Right Move   A Done   B Back");
    fresh = 1;
    for (;;) {
        show_id(last, len, pos);
        u32 k; while (!(k = keys())) ;
        if (k & (B | NEW)) return 0;
        if (k & A) { for (i = con.opt; i < len; i++) if (last[i] == ' ') len = con.opt; for (i = 0; i < 16; i++) id[i] = i < len ? last[i] : 0; return 1; }
        if (k & LEFT) { i = pos; while (i && fixed(of[--i])) { } if (!fixed(of[i])) pos = i; }
        if (k & RIGHT) { i = pos; while (i + 1 < len && fixed(of[++i])) { } if (!fixed(of[i])) pos = i; }
        u32 c = last[pos], any = of[pos] == 'X', lo = of[pos] == 'A' ? 'A' : '0', hi = of[pos] == '9' ? '9' : 'Z';
        u32 none = pos >= con.opt ? ' ' : 0;
        if (k & UP) last[pos] = c == ' ' ? lo : c == hi ? (none ? none : lo) : any && c == '9' ? 'A' : c + 1;
        if (k & DOWN) last[pos] = c == ' ' ? hi : c == lo ? (none ? none : hi) : any && c == 'A' ? '9' : c - 1;
    }
}
// The page that comes, at once: what it is called, and what the program is doing. Then the save or the reading may take its time.
NOINLINE static void leave_page(const char *what) {
    static u8 folder[64]; no_pill(); bar(0, 0); small_rows = 2; place(0, TEXT_X, 1); platform_name(here, folder, 64);
    line(0, folder, GREY_TEXT); bottom2("", what); seen_now();
}
static void too_many(void) { note = "Too many cheats on."; note2 = "Turn another off first."; }
// All cheats that can be used on, or all off.
NOINLINE static void set_all(u32 to) { for (u32 i = 0; i < ncheats; i++) on[i] = to && !unknown[i]; }
// The cheats of a list. Every change is saved by itself: a moment after the last one, when the page closes, or at once when the Pocket's menu opens: that is the way to quit.
static u8 copy_name[64];       // the copy whose cheats these are
static u32 cur, top, failed, full, lit, fit;       // cur: the chosen row; full: its cheat can't go on too; lit: how many codes are on; fit: all cheats together can be on
// ---- which cheats the page has, by row: in the order of the list or from A to Z, all of them or those that are on, and with what was typed in their names
static u16 order[MAX_CHEATS] HIGH, hits[MAX_CHEATS] HIGH; static u32 nhits;
static u32 sorted, only_on;             // the options
#define TYPED 24u
static u8 typed[9 + TYPED + 1] = "Search:  "; static u32 ntyped; static u32 stale;        // stale: the rows are still those before the last letter; 1: some of them stay, 2: others can come
#define find (typed + 9)
NOINLINE static u32 after(u32 a, u32 b) {        // a comes after b
    const u8 *p = names + name_at[a], *q = names + name_at[b]; u32 x, y;
    do { x = upper(*p++); y = upper(*q++); } while (x == y && x);
    return x != y ? x > y : a > b;
}
static u8 order_is;      // what order[] was made for
NOINLINE static void put_in_order(void) {
    order_is = sorted;
    static const u16 gaps[] = {701, 301, 132, 57, 23, 10, 4, 1}; u32 i, j;
    for (i = 0; i < ncheats; i++) order[i] = i;
    if (sorted) for (u32 g = 0; g < 8; g++) for (i = gaps[g]; i < ncheats; i++) { u32 c = order[i]; for (j = i; j >= gaps[g] && after(order[j - gaps[g]], c); j -= gaps[g]) order[j] = order[j - gaps[g]]; order[j] = c; }
}
NOINLINE static u32 has_typed(const u8 *s) {
    u32 one = upper(find[0]); if (!one) return 1;
    for (; *s; s++) if (upper(*s) == one) { u32 i = 1; while (find[i] && upper(s[i]) == upper(find[i])) i++; if (!find[i]) return 1; }
    return 0;
}
NOINLINE static void find_hits(void) {
    u32 n = stale == 1 ? nhits : ncheats; const u16 *from = stale == 1 ? hits : order; if (!stale) return;
    nhits = stale = cur = top = 0;
    for (u32 i = 0; i < n; i++) { u32 c = from[i]; if ((!only_on || on[c]) && has_typed(names + name_at[c])) hits[nhits++] = c; }
}
static void go_to(u32 c) { cur = 0; while (cur < nhits && hits[cur] != c) cur++; if (cur == nhits) cur = 0; }      // its row, else the first
static u32 mode, on_page, was_on;        // was_on: the cheat that was chosen when the search began
enum { LIST, SEARCH, OPTIONS };
// All cheats, or with the options as they are now, with cheat c chosen.
NOINLINE static void all_rows(u32 c) { ntyped = find[0] = 0; stale = 2; find_hits(); if (!nhits) { only_on = 0; stale = 2; find_hits(); } go_to(c); }
NOINLINE static void to_list(void) { find_hits(); if (!nhits) all_rows(0); mode = LIST; fresh = 1; }
static const u8 *whose(void) { return at_copy ? copy_name : list_name; }
NOINLINE static void name_line(void) {     // the title: the list's name or what was typed, and how many cheats there are when that isn't all
    said_at = 0; said[0] = 0; if (nhits != ncheats || ntyped) { add_num(nhits); add(" of "); add_num(ncheats); }
    title_line(ntyped && mode == LIST ? typed : whose(), said);
}
NOINLINE static void cheat_line(u32 n, u32 i, u32 chosen) {
    if (i >= nhits) { line(n, STR(""), 0); return; }
    u32 c = hits[i]; line(n, names + name_at[c], (on[c] ? SWITCH | IS_ON : SWITCH) | (unknown[c] ? GREY_TEXT : 0) | chosen);
}
NOINLINE static void show_cheats(void) {
    // Short news stands in the place of the game's code, at the bottom right. A longer message takes the last two rows' place.
    const char *a = note, *b = note2, *right = con.by == BY_PATTERN ? (const char *)id : ""; u32 c = hits[cur];
    if (note == saved) { a = ""; right = saved; }
    if (unknown[c] && !failed) { a = unknown[c] & 8 ? "This list can't switch this cheat yet. In Pocket Sync or" : unknown[c] & 4 ? "This cheat is too long for the core:" : unknown[c] & 2 ? "This cheat has a ? in its code." : "This cheat can't be used:"; b = unknown[c] & 8 ? "pupdate, run the plugin \"Update Cheat Files\"." : unknown[c] & 4 ? "it has more codes than fit." : unknown[c] & 2 ? "Put a value there on a computer." : "this core doesn't support this type of code."; }
    seen = a[0] ? SMALL_ROWS_SEEN - 2 : SMALL_ROWS_SEEN;
    if (cur < top) top = cur;
    if (cur >= top + seen) top = cur - seen + 1;
    if (top + seen > nhits) top = nhits > seen ? nhits - seen : 0;
    step_to(top); bar(top, nhits); if (a[0] || noted) notes(a, b, RED);
    for (u32 i = 0; i < seen; i++) cheat_line(i + 1, top + i, top + i == cur ? CHOSEN : 0);
    start_line(); if (!unknown[c] && !full) add(on[c] ? "A Turn Off   " : "A Turn On   ");
    add("X Options   "); if (failed != 1) add("Y Search   "); add(failed == 1 ? "B Leave Unsaved" : "B Back"); if (failed) right = "";
    yellow = sorted | only_on | (ntyped ? 8 : 0); u32 room = bottom2(said, saving ? "Saving..." : right);
    if (!room && right[0] && nhits == ncheats && !ntyped) title_line(whose(), right); else name_line();      // a long code has no room at the bottom
}
static u32 key_row = 2, key_at = 4, key_want = 4;        // the chosen key; want: where it would be in the longest row
NOINLINE static void show_keys(u32 new) {
    static u32 row, at;
    if (new) for (u32 r = 0; r < KEY_ROWS; r++) draw_keys(r, r == key_row ? key_at : 12);
    else if (row != key_row || at != key_at) { if (row != key_row) draw_keys(row, 12); draw_keys(key_row, key_at); }
    row = key_row; at = key_at; draw_field(typed);
    if (!fresh && press_waits()) return; // what is typed fast is seen at once, and the cheats when there is time. A page that is new comes whole: what was pressed before it is forgotten, and nothing would draw the rest
    find_hits(); seen = 6; bar(0, nhits); name_line();
    for (u32 i = 0; i < 6; i++) if (i || nhits) cheat_line(i + 1, i, 0); else line(1, STR("No cheat with this in its name."), GREY_TEXT);
    bottom(ntyped ? nhits ? "A Type   B Delete   X Space   Y Done" : "A Type   B Delete   X Space" : "A Type   B Back");
}
NOINLINE static void type_key(u32 k) {
    if (k & (UP | DOWN)) { key_row = (key_row + (k & UP ? KEY_ROWS - 1 : 1)) & (KEY_ROWS - 1); u32 in = key_row == 3; key_at = key_want < in ? 0 : key_want - in; if (key_at >= key_count[key_row]) key_at = key_count[key_row] - 1u; }
    if (k & LEFT) key_at = key_at ? key_at - 1 : key_count[key_row] - 1u;
    if (k & RIGHT) key_at = key_at + 1u < key_count[key_row] ? key_at + 1 : 0;
    if (k & (LEFT | RIGHT)) key_want = key_at + (key_row == 3);
    if (k & (A | X) && ntyped < TYPED && (k & A || (ntyped && find[ntyped - 1] != ' '))) {
        u32 c = k & A ? (u8)key[key_row][key_at] : ' '; find[ntyped++] = c >= 'A' ? c + 32 : c; find[ntyped] = 0; if (!stale) stale = 1;
    }
    else if (k & (B | Y)) {
        if (!ntyped) { all_rows(was_on); mode = LIST; fresh = 1; }
        else if (k & B) { find[--ntyped] = 0; stale = 2; }
        else { find_hits(); if (nhits) to_list(); }
    }
}
static u32 option;                       // the chosen one
NOINLINE static void show_options(void) {
    title_line(STR("Options"), ""); bar(0, 0);
    line(1, STR(sorted ? "Sort: A to Z" : "Sort: Default"), option ? 0 : CHOSEN);
    line(2, STR(only_on ? "Show: Only cheats that are on" : "Show: All cheats"), (option == 1 ? CHOSEN : 0) | (lit || only_on ? 0 : GREY_TEXT));
    line(3, STR(lit ? "Turn All Cheats Off" : "Turn All Cheats On"), (option == 2 ? CHOSEN : 0) | (lit || fit ? 0 : GREY_TEXT));
    yellow = sorted << 1 | only_on << 2;
    bottom(option == 2 ? lit ? "A Turn Off   B Back" : fit ? "A Turn On   B Back" : "B Back" : option && !lit && !only_on ? "B Back" : "A Change   B Back");
}
// 1: all go off, 2: all go on.
NOINLINE static u32 option_key(u32 k) {
    u32 all = 0;
    if (k & UP) option = option ? option - 1 : 2;
    if (k & DOWN) option = option < 2 ? option + 1 : 0;
    if (k & A) { if (!option) sorted ^= 1; else if (option == 1) only_on ^= lit || only_on; else all = lit ? 1 : fit ? 2 : 0; }
    if (all || k & (B | X)) { u32 c = hits[cur], was = top; if (sorted && order_is != sorted && ncheats > 99) { bottom2("", "Sorting..."); seen_now(); } if (order_is != sorted) put_in_order(); stale = 2; find_hits(); if (!nhits) all_rows(c); go_to(c); top = was; mode = LIST; fresh = 1; }
    return all;
}
NOINLINE static void show_page(void) {
    u32 new = mode != on_page; on_page = mode; if (new) { no_pill(); small_rows = 2; }        // another page: everything goes
    place(0, TEXT_X, 1);
    if (mode == LIST) show_cheats(); else if (mode == SEARCH) show_keys(new); else show_options();
}
NOINLINE static void move_to(u32 k) {
    if (k & 15 && !failed) { full = 0; note = note2 = ""; }
    if (k & UP) cur = cur ? cur - 1 : nhits - 1;
    if (k & DOWN) cur = cur + 1 < nhits ? cur + 1 : 0;
    if (k & LEFT) cur = cur > seen ? cur - seen : 0;
    if (k & RIGHT) cur = cur + seen < nhits ? cur + seen : nhits - 1;
}
// During a save, up, down, left and right work at once; other buttons have to wait for its end.
NOINLINE static void moves(void) { move_text(); u32 k = next_button(15); if (k) { if (mode == LIST) move_to(k); else if (mode == SEARCH) type_key(k); else option_key(k); show_page(); seen_now(); } }
NOINLINE static void cheats_page(void) {
    u32 dirty = 0, changed = 0; failed = full = mode = on_page = only_on = 0; fresh = 1;
    set_all(1); lit = count_on(); fit = lit && lit <= (con.in_place ? 32 : con.max); set_all(0); choices(); lit = count_on(); if (con.in_place) mark_list(list_path, lit); if (moved) { if (lit) { dirty = 1; changed = frame(); } else load_image(); } note = lost ? "List too long: its end is left out." : ""; note2 = "";
    put_in_order(); all_rows(0); cur = 0;
    for (;;) {
        show_page();
        u32 k; do k = keys(); while (!k && !(dirty && !failed && (in_menu() || frame() - changed >= 45)));
        u32 all = 0, c = hits[cur];
        if (k && !(k & NEW)) {
            if (mode == SEARCH) { type_key(k); continue; }
            if (mode == OPTIONS) { all = option_key(k); if (!all) continue; }
            else if (k & X) { mode = OPTIONS; option = 0; fresh = 1; continue; }
            else if (k & Y && failed != 1) { mode = SEARCH; was_on = c; fresh = 1; continue; }
            else if (k & B && (ntyped || only_on) && !failed) { only_on = 0; all_rows(c); note = note2 = ""; full = 0; fresh = 1; continue; }        // first back to the whole list
        }
        u32 leave = k & (B | NEW);
        if (leave) { leave_page(dirty && !failed ? "Saving..." : "Reading..."); fresh = 1; }
        if (failed && leave) { if (!con.in_place) load_image(); return; }
        if (dirty && !all && (!k || leave)) {
            if (!leave) { saving = 1; if (mode == LIST) show_cheats(); }
            u32 no = con.in_place ? 0 : ncopies ? save_copies() : !rebuild(find_game(), 1);
            if (no) { note = no > 1 ? "Not saved: too many cheats on in one copy." : "Not saved: too many games have cheats on."; note2 = no > 1 ? "Turn some off there first." : "Turn off another game first."; failed = fresh = 1; full = 0; }
            else { u32 e = con.in_place ? save_list() : save_image(); result(e); if (e) { failed = 1 + con.in_place; full = 0; fresh = 1; lit = count_on(); } else { dirty = 0; if (full) too_many(); } }
            saving = 0; if (failed && mode != LIST) to_list();
        }
        if (leave && !failed) return;
        if (!all) move_to(k);
        if (all || (k & A && !unknown[c])) {
            if (all) set_all(all > 1); else on[c] ^= 1;
            note = note2 = ""; full = 0;
            if (count_on() > con.max) { on[c] = 0; full = 1; too_many(); if (failed) dirty = 1; }
            else dirty = 1;
            fresh |= failed; failed = 0; changed = frame(); lit = count_on();
        }
    }
}
// A list in a slot, and its cheats; find_console came first. of: the game it was saved for, when it is opened again; 0 for a new pick.
NOINLINE static void open_list(u32 slot, u32 size, const u32 *of) {
    static u8 its[16]; u32 i;
    for (i = 0; i < 16; i++) its[i] = of ? ((const u8 *)of)[i] : 0;
    if (load_list(slot, size)) { if (terr) card_error("This list", 2); else wrong("Can't read this list", "It has to be a text file. HOW-TO-ADD-CHEATS.txt", "on the SD card says what goes in it.", ADD); return; }
    if (!ncheats) { start_line(); add("This file has no cheats for "); add((const char *)con.name); add("."); wrong("No cheats found", said, "See HOW-TO-ADD-CHEATS.txt on the SD card.", ADD); return; }
    if (of) for (i = 0; i < 16; i++) id[i] = its[i];
    else if (!id[0]) for (i = 0; i < img[3]; i++) { u32 *t = game(i), j = 0; const u8 *p = path_of(t); while (p[j] && p[j] == list_path[j]) j++; if (j && p[j] == list_path[j]) { copy(id, (const u8 *)t, 16); break; } }   // entered before
    if (con.by == BY_PATTERN && !id[0] && !enter_id()) { leave_page("Reading..."); return; }
    if (con.by == BY_PATTERN && pattern_length() < 12) ids[3] = ncopies ? 0 : check;
    // The same list, now for another name (a renamed game, or the line is new or gone): its choices go along.
    moved = 0;
    if (!con.in_place && !ncopies) for (i = 0; i < img[3]; i++) {
        u32 *t = game(i); if (!list_path[0] || !same(path_of(t), list_path) || !same_id(t, 12) || same_id(t, 16)) continue;
        moved = 1; if (find_game() == img[3]) t[3] = ids[3]; else rebuild(i--, 0);       // that was for a copy that is gone
    }
    cheats_page();
}
// ---- the first pages, consoles and then the games of one: every list in games.txt, because no core can see which files are on the card. The plugin writes that file, and
// a picked list is added to it here. A path (after dir) each, in the room of the names; on: it has cheats on.
// Behind it |, * for a list with cheats on or -, and the console's tag: only for lists that hold the switches themselves. In the room of the names a 0 stands for the |.
// A line of a folder alone, "gbc/|Game Boy Color", says what to call it.
static u32 leave;    // no cheats go off now: a picked file may be the one that is gone, under a new name
static u8 new_pick[PATH], gone[PATH];     // to add, to leave out
#define shown first     // what a page shows, by row, as numbers of games (of each console its first), and whether a game has cheats on
#define marked unknown
static u32 same_folder(const u8 *a, const u8 *b) { while (*a == *b && *a && *a != '/') { a++; b++; } return *a == '/' && *b == '/'; }
static u8 *game_path(u32 i) { return names + name_at[i]; }
static u8 *mark_of(u32 i) { u8 *p = game_path(i); while (*p++) { } return p; }       // the mark and the tag
static u32 is_whole(u32 i) { return mark_of(i)[1] == '*'; }
static u32 only_name(u32 i) { return mark_of(i)[-2] == '/'; }      // it is no list
NOINLINE static void add_game(const u8 *p, const u8 *mark) {
    u32 at = name_at[ngames]; if (ngames == MAX_CHEATS || at + PATH + 28 > sizeof store.all) return;
    while ((names[at++] = *p++)) { }
    for (u32 i = 0; i < 24 && mark[i]; i++) names[at++] = mark[i];
    names[at++] = 0;
    on[ngames++] = 0; name_at[ngames] = at;
}
// The list a game in the core's file came from; like: a path in the same console's folder. Without one its name, or its id.
NOINLINE static void saved_path(const u32 *t, const u8 *like, u8 *to) {
    const u8 *p = path_of(t); if (p[0]) { copy(to, p, PATH); return; }
    u32 n = 0, i, most = t[7] ? 32 : 16; while (like[n] != '/') { to[n] = like[n]; n++; }
    to[n++] = '/'; p = t[7] ? (const u8 *)(img + (t[7] >> 2)) : (const u8 *)t;
    for (i = 0; i < most && p[i]; i++) to[n++] = p[i];
    copy(to + n, (const u8 *)".cht", 5);
}
static const u8 no_mark[] = "-";
static u8 new_mark[8];                  // of new_pick
// Which games of one console have cheats on.
NOINLINE static void mark_games(const u8 *like) {
    u8 *p = other;
    u32 e = find_console(like);
    if (e && steps == CHECK) return;
    if (e) { title = ""; return; }      // what is wrong is said when one is opened
    if (con.in_place) { for (u32 i = 0; i < ngames; i++) if (same_folder(game_path(i), like)) on[i] = mark_of(i)[0] == '*'; return; }
    for (u32 i = 0, j; i < img[3]; i++) {
        saved_path(game(i), like, p);
        if (!leave && path_of(game(i))[0] && open_name(p, 0, 0) == 3 && !open_name((const u8 *)games_file, 0, 0)) {     // its cheat file was deleted: its cheats go off. find_games then begins again
            rebuild(i, 0); if (save_image()) { leave = 1; mark_games(like); } else { copy(gone, p, PATH); note = "A cheat file was removed from the SD card."; note2 = "Its cheats are off now."; }
            return;
        }
        for (j = 0; j < ngames && !same(game_path(j), p); j++) { }
        if (j == ngames) add_game(p, no_mark);
        if (j < ngames) on[j] = 1;
    }
}
static u32 tag_in(u32 i) { const u8 *m = mark_of(i) + 1; u32 r = 0; for (u32 k = 0; k < 32 && *m; k += 8) r |= (u32)*m++ << k; return r; }
NOINLINE static void find_games(void) {
    u32 size, n, i, j, write, row;
again:
    row = write = ngames = terr = name_at[0] = 0; for (i = 0; i < TAGS; i++) platform[i].folder = platform[i].name[0] = 0; n = open_name((const u8 *)games_file, 0, 0);
    if (!n && (size = slot_size(FILE_SLOT)) >= 4) {
        start_reading(FILE_SLOT, size);
        while (next_line()) {
            for (i = 0; text[i] && text[i] != '/'; i++) { }
            if (!i || i >= 70 || !text[i] || text[0] == ';') continue;
            while (text[i] && text[i] != '|') i++;
            j = text[i]; text[i] = 0; if (i >= PATH) continue;
            if (same(text, gone)) write = 1; else add_game(text, j ? text + i + 1 : no_mark);
        }
    }
    if (terr) n = 2;
    if (n && n != 3) { ngames = 0; card_error(games_file, n); return; }      // or a list of one game would take its place
    gone[0] = 0;
    if (new_pick[0]) { for (i = 0; i < ngames && !same(game_path(i), new_pick); i++) { } if (i == ngames) { add_game(new_pick, new_mark); write = 1; } }
    if (write) {                           // one path a line; what is left of the last word: empty lines
        n = name_at[ngames]; for (i = 0; i < ngames; i++) mark_of(i)[-1] = '|'; for (i = 0; i < n; i++) if (!names[i]) names[i] = '\n';
        while (n & 3) names[n++] = '\n';
        if (open_name((const u8 *)games_file, CREATE | RESIZE, n) < 2 && n) apf(WRITE, FILE_SLOT, 0, (u32 *)names, n);    // without it the page still works
        for (i = 0; i < n; i++) if (names[i] == '\n' || names[i] == '|') names[i] = 0;
    }
    new_pick[0] = 0; n = ngames;
    for (i = 0; i < n; i++) {
        if (only_name(i)) continue;
        for (j = 0; j < i && (only_name(j) || !same_folder(game_path(j), game_path(i))); j++) { }
        if (j == i) {
            mark_games(game_path(i));
            if (row < TAGS) {
                u8 *name = platform[row].name; if (!con.in_place) copy(name, con.name, 24);
                else for (j = 0; j < n; j++) if (only_name(j) && same_folder(game_path(j), game_path(i))) copy(name, mark_of(j), 24);
                platform[row].folder = crc_to(game_path(i), '/'); tags[row++] = con.in_place ? tag_in(i) : tag();
            }
        }
        if (title[0]) return;
        if (gone[0]) goto again;
    }
}
// The rows of the page: how many.
NOINLINE static u32 find_rows(void) {
    u32 n = 0;
    for (u32 i = 0, j; i < ngames; i++) {
        if (only_name(i) || (here[0] && !same_folder(game_path(i), here))) continue;
        for (j = here[0] ? n : 0; j < n && !same_folder(game_path(shown[j]), game_path(i)); j++) { }
        if (j == n) { shown[n] = i; marked[n++] = here[0] && on[i]; }
    }
    return n;
}
// What people see of row i of n; with the cheat device where the one beside it would read the same.
NOINLINE static void row_title(u32 i, u32 n, u8 *to) {
    u8 *next = other; const u8 *p = game_path(shown[i]);
    if (!here[0]) { platform_name(p, to, 64); return; }
    all_discs = is_whole(shown[i]); title_of(p, to, PATH, 0);
    for (u32 j = i ? i - 1 : 1; j <= i + 1 && j < n; j += 2) { all_discs = is_whole(shown[j]); title_of(game_path(shown[j]), next, PATH, 0); if (same(next, to)) { all_discs = 0; title_of(p, to, PATH, 1); return; } }
}
// A list by its path. t: the game its cheats are on for.
NOINLINE static void open_there(const u8 *list, const u32 *t) {
    u32 e = open_name(list, 0, 0);
    if (e == 3) { copy(gone, list, PATH); wrong("List not found", "This list was moved, renamed or deleted.", t ? "Its cheats stay on. Pick the list again." : "If you still have it, pick it again.", PICK); }
    else if (e) card_error("This list", e);
    else { open_list(FILE_SLOT, slot_size(FILE_SLOT), t); note = note2 = ""; }
}
// What people see of a name.
NOINLINE static void printed(const u8 *p, u8 *to, u32 room) { while (*p && --room) { *to++ = *p < ' ' || *p > '~' ? '?' : *p; p++; } *to = 0; }
// A game that is on the card more than once, under several file names: which copy, or all of them. copies.txt, from the plugin, has the list's path and then a line with + for each copy, or with * for one with several discs.
// 0: it has no copies, and nothing was shown.
NOINLINE static u32 open_copies(const u8 *list) {
    u32 at = 0, i, j, k = 0, e, there = ngames; u32 *t;
    if (con.in_place || con.by != BY_PATTERN || pattern_length() > 11) return 0;
    for (;;) {
        ngames = terr = j = discs = name_at[0] = 0; add_game((const u8 *)"All copies", no_mark); e = open_name((const u8 *)copies_file, 0, 0);
        if (!e) {
            start_reading(FILE_SLOT, slot_size(FILE_SLOT));
            while (next_line()) { if (text[0] != '+' && text[0] != '*') j = same(text, list); else if (j && tlen < PATH && ngames <= COPIES) { discs |= text[0] == '*'; add_game(text + 1, no_mark); } }
            if (terr) e = 2;
        }
        i = ngames; if (i < 3) ngames = there;
        if (e && e != 3) { card_error(copies_file, e); return 1; }
        if (i < 3) return 0;
        on[0] = 1;
        for (i = 1; i < ngames; i++) { sums[i - 1] = check_of(game_path(i)); for (j = 0; j < img[3]; j++) { t = game(j); if (same(path_of(t), list) && (!t[3] || t[3] == sums[i - 1])) on[i] = 1; } on[0] &= on[i]; }
        nhits = ngames; cur = at; top = failed = was_seen = 0; fresh = 1; title_of(list, list_name, 64, 0);
        do {
            place(0, TEXT_X, 1); seen = SMALL_ROWS_SEEN - 2; if (cur < top) top = cur; if (cur >= top + seen) top = cur - seen + 1;
            step_to(top); bar(top, ngames); notes("A change in All copies goes to every copy.", "You can then still change each copy by itself.", BLUE); line(0, list_name, GREY_TEXT);
            for (i = 0; i < seen; i++) {
                j = top + i; if (j >= ngames) { line(i + 1, STR(""), 0); continue; }
                printed(game_path(j), text, LETTERS); line(i + 1, text, (j == cur ? CHOSEN : 0) | (on[j] ? SWITCH | IS_ON : 0));
            }
            bottom("A Open    B Back"); while (!(k = keys())) ;
            if (k & (B | NEW)) { leave_page("Reading..."); note = note2 = ""; return 1; }
            move_to(k);
        } while (!(k & A));
        at = at_copy = cur; printed(game_path(at), copy_name, 64); ncopies = ngames - 1; busy_page();
        open_there(list, 0); ncopies = at_copy = 0; if (title[0] || new_list) return 1;
    }
}
#ifdef HOST
#define main cheats_main
#endif
void main(void) {
    static u8 chosen[PATH], folder[64]; u32 cur = 0, top = 0, last = 0, sure = 0, again = 2, rows = 0, k, i, looked; note = note2 = "";
    small_rows = 2; place(0, TEXT_X, 0); while (!ready()) ;
    new_size = slot_size(LIST_SLOT); new_list = new_size != 0; if (new_list) forget_pick();
    busy_page(); leave = new_list; find_games(); looked = !new_list;
    for (;;) {
        if (new_list) {
            new_list = all_discs = 0; again = 1; sure = 0; busy_page(); if (new_pick[0]) find_games();      // the one before was left by picking this one
            wrong("Wrong folder", "This file isn't in Assets/cheats/common/<platform>,", "so its cheats can't be changed here.", MOVE);
            if ((i = apf(GETFILE, LIST_SLOT, 0, path, 0))) card_error("This file", i);
            else if (has((u8 *)path, "/ASSETS/CHEATS/COMMON/")) {
                copy(chosen, (u8 *)path + sizeof dir - 1, PATH);
                if (!find_console(chosen)) { copy(here, chosen, PATH); if (!open_copies(chosen)) open_list(LIST_SLOT, new_size, 0); if (!title[0]) { copy(new_pick, chosen, PATH); u32 any = 0; if (con.in_place) for (i = 0; i < ncheats; i++) any |= code[i][1]; copy(new_mark, (const u8 *)(any & SAVED ? "*" : "-"), 8); } }
            }
            note = note2 = ""; continue;
        }
        if (again && !title[0]) {
            if (again == 1) { leave = looked; find_games(); looked = 1; }
            again = was_seen = 0; fresh = 1; rows = find_rows(); if (!rows) { here[0] = 0; rows = find_rows(); if (!rows) ngames = 0; }
            if (cur >= rows) cur = rows ? rows - 1 : 0;
            for (i = 0; i < rows; i++) if (here[0] ? same(game_path(shown[i]), chosen) : same_folder(game_path(shown[i]), chosen)) cur = i;
        }
        if (title[0] || !ngames) {
            u32 of = (title[0] && steps == CHECK ? A : 0) | (ngames ? B : 0) | NEW; help_page(); while (!((k = keys()) & of)) ;
            if (k & A) { title = ""; again = 1; busy_page(); }
            if (k & B) { title = ""; fresh = 1; leave_page("Reading..."); }
            continue;
        }
        const u8 *it = game_path(shown[cur]); place(0, here[0] ? TEXT_X : MENU_X, here[0] != 0);
        const char *a = sure ? all_off_q : note, *b = sure ? "" : note2; u32 colour = a == fault ? RED : 0;
        if (!here[0] && !a[0]) { a = "Missing a game? Add it by pressing the Analogue button,"; b = "going to Core Settings and selecting Load Cheat File."; colour = BLUE; }
        seen = !here[0] ? ROWS : a[0] ? SMALL_ROWS_SEEN - 2 : SMALL_ROWS_SEEN;
        if (cur < top) top = cur;
        if (cur >= top + seen) top = cur - seen + 1;
        if (top + seen > rows) top = rows > seen ? rows - seen : 0;
        u32 still = step_to(top); side_at = top; bar(top, rows); if (a[0] || noted) notes(a, b, colour); platform_name(here[0] ? here : (const u8 *)"Platforms/", folder, 64); line(0, folder, GREY_TEXT);
        for (i = 0; i < seen; i++) {
            u32 g = top + i; if (still && g != cur && g != last) continue;
            if (g >= rows) { line(i + 1, STR(""), 0); continue; }
            row_title(g, rows, text); line(i + 1, text, (g == cur ? CHOSEN : 0) | (marked[g] ? SWITCH | IS_ON : 0));
        }
        last = cur; bottom(sure ? all_off : !here[0] ? "A Open" : marked[cur] ? "A Open    X Turn All Off    B Back" : "A Open    B Back");
        while (!(k = keys())) ;
        note = note2 = "";
        if (k & X && !sure) { sure = fresh = marked[cur]; continue; }
        if (!here[0] ? k & A : k & B && !sure) { copy(chosen, it, PATH); if (here[0]) here[0] = 0; else { copy(here, it, PATH); cur = 0; } again = 2; continue; }
        if (k & (A | X) && !(sure && k & A)) {
            u8 *file = other; const u32 *t = 0; u32 many = mark_of(shown[cur])[0] == '+'; all_discs = is_whole(shown[cur]); copy(chosen, it, PATH); again = 1;
            if (k & X) { notes("", "", 0); bottom2("", "Saving..."); seen_now(); } else busy_page();
            if (find_console(chosen)) { sure = 0; continue; }
            for (i = 0; i < img[3]; ) {
                saved_path(game(i), chosen, file); if (!same(file, chosen)) { i++; continue; }
                if (k & X) { rebuild(i, 0); continue; }
                t = game(i); break;
            }
            if (k & X && !con.in_place) { u32 e = save_image(); if (e) result(e); }
            else if (k & X && !open_name(chosen, 0, 0)) { u32 e = load_list(FILE_SLOT, slot_size(FILE_SLOT)); if (e) card_error("This list", 2); else { set_all(0); if ((e = save_list())) result(e); } }
            else if (!many || !open_copies(chosen)) open_there(chosen, t);
        }
        if (k & UP) cur = cur ? cur - 1 : rows - 1;
        if (k & DOWN) cur = cur + 1 < rows ? cur + 1 : 0;
        if (k & LEFT) cur = cur > seen ? cur - seen : 0;
        if (k & RIGHT) cur = cur + seen < rows ? cur + seen : rows - 1;
        fresh |= sure; sure = 0;
    }
}
