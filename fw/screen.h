// SPDX-License-Identifier: MIT
// The picture in the style of the Pocket's own menu: 267 x 240 points, black, white letters, a white pill on the chosen
// line. The title and seven lines of 28 points in the Pocket's large letters, the last one's place for two small ones with a message, and the bottom line for the buttons.
// The games and the cheats are lists as the Pocket's own file browser has them: a title and fourteen lines of 14 points, small letters; a message takes the last two.
// A line has its text, a quarter in as in the Pocket's own menus on the platforms' page, and over the full width elsewhere, because cheats have long names; and in the
// small lists a switch: filled with white for on, a ring for off. The pill turns black and white around, so on the chosen line on is drawn as a ring and off as a disc.
// cheat_hw.h has the points (POINTS, 9 words a row), and SHOW for the rest, which the hardware draws: the pill, which texts are grey, the switches, the scroll bar, and where each
// small line has its points. A list that moves a line draws one new line where nobody sees it (HIDDEN), and is then seen in one picture.
#include "font.h"
#define STR(s) ((const u8 *)(s))
#define LINES 15u
#define LARGE_LINES 8u
#define NOTES 7u                       // the band of the two small lines
#define BOTTOM 8u
#define WORDS 9u
#define BAND 28u
#define TEXT_X 12u
#define MENU_X 69u                     // the text and the pill (at 53) where the Pocket's own menus have them
#define END_X 255u                     // text ends here, the pill at 263
#define SWITCH_X 251u                  // 10 points wide, two inside the pill's end; the hardware draws it
#define SWITCH_END 240u                // text ends here on a line with a switch
#define NO_PILL 15u
enum { NOTE_1 = LINES, NOTE_2, RIGHT_TEXT, BOTTOM_TEXT, CORNER_TEXT };
#ifdef HOST
#define HOSTED
u8 host_line[20][256]; u32 host_scroll;
static void record(u32 n, const u8 *s) { u32 i = 0; for (; i < 255 && s[i]; i++) host_line[n][i] = s[i]; host_line[n][i] = 0; }
#else
#define HOSTED static
#define record(n, s) ((void)(n))
#endif
static u32 text_x = TEXT_X; HOSTED u32 small_rows;     // the page is a list: a title and lines, all small
static u32 points[BAND * WORDS] HIGH;         // one band before it is shown
static u32 grey_bits, alarm;            // alarm: the colour behind the message
enum { RED = 1, BLUE = 2 };
static u32 moving, move_line, move_since; HOSTED u32 move_at; static u32 bar_top, bar_len;
static u32 switches;                    // two bits a line: 1 a ring, 3 a disc
static u32 field;                       // the chosen line is the one that is typed in: dark grey, its letters white
HOSTED u32 yellow; static u32 tint;    // yellow: 1 X and its word in the bottom line, 8 Y and its word, 2 and 4 the small lines 1 and 2
static u32 pill_at, unseen;             // unseen: SHOW has news
#define HIDDEN 15u
static u8 place_of[HIDDEN + 1];         // where each small line has its points
// moving: how many points the chosen text is too long for its line

static u32 letter(u32 c) { return c < 32 || c > 127 ? '?' - 32 : c - 32; }
NOINLINE static u32 width(const u8 *s, const u8 *step) { u32 w = 0; while (*s) w += step[letter(*s++)]; return w; }
// n rows of a letter with its left edge at x
NOINLINE static void draw_rows(int x, u32 y, const u32 *rows, u32 n) {       // x < 0: the part of it that is on the screen
    int at = x >> 5; u32 *p = points + ((y << 3) + y) + at, s = (u32)x & 31;
    for (; n; n--, rows++, p += WORDS) { u32 r = *rows; if (r) { if (at >= 0) p[0] |= r >> s; if (s) p[1] |= r << (32 - s); } }
}
// One letter with its baseline over row base; to: how far the next one is.
NOINLINE static u32 draw_letter(int x, u32 base, u32 c, u32 small) {
    if (!small) { draw_rows(x, base - LARGE_BASE, large_font[c], LARGE_ROWS); return large_step[c]; }
    u32 rows[SMALL_ROWS]; for (u32 i = 0; i < SMALL_ROWS; i++) rows[i] = (u32)small_font[c][i] << 24;
    draw_rows(x, base - SMALL_BASE, rows, SMALL_ROWS); return small_step[c];
}
NOINLINE static u32 draw_small(u32 x, u32 base, const u8 *s) { for (; *s && x < 262; s++) x += draw_letter((int)x, base, letter(*s), 1); return x; }
NOINLINE static void wipe(void) { for (u32 i = 0; i < BAND * WORDS; i++) points[i] = 0; }
// The lines 2 to 6 stand this many rows higher on some pages. The picture's memory can only be written.
HOSTED u32 lifted;
// The platforms' short names (the tag in the console file), in the empty column at the left of theirs; side_at: the one of the first line.
#define TAGS 32u
HOSTED u32 tags[TAGS], side_at;
NOINLINE static u32 line_y(u32 n) { if (small_rows) { n = place_of[n]; return !n ? 2 : n == HIDDEN ? 240 : 8 + (n << 4) - (n << 1); } return 2 + (n << 5) - (n << 2) - (n > 1 && n < NOTES ? lifted : 0); }
NOINLINE static void show(u32 y, u32 rows) {
    u32 *p = points; volatile u32 *to = POINTS + (y << 3) + y;
    COST(rows); for (u32 n = (rows << 3) + rows; n; n--) *to++ = *p++;
}
static u32 kept;                         // points at the end of the title for the text there
static u32 text_end(u32 sw) { return (sw ? SWITCH_END : END_X) - kept; }
#define OFF 4096u
// Text between text_x and the line's end; skip: points it has moved to the left. dots: ... in the middle when it is too long,
// so that its end, often a version or a region, can be read.
NOINLINE static void draw_text(const u8 *s, u32 skip, u32 dots, u32 sw, u32 small) {
    const u8 *step = small ? small_step : large_step; u32 base = small ? 11 : 21;
    u32 x = text_x - skip + OFF, end = text_end(sw) + OFF, half = (text_x + OFF + end) >> 1; dots = dots && width(s, step) > end - OFF - text_x;      // x stays above 0 for the longest name
    for (; *s && x < end; s++) {
        if (dots && x + step[letter(*s)] > half - 6) {
            for (dots = 0; dots < 3; dots++) x += draw_letter((int)(x - OFF), base, '.' - 32, small);
            dots = 0; while (*s == ' ' || width(s, step) > end - x) s++;
        }
        u32 c = letter(*s);
        if (x + 20 > text_x + OFF) draw_letter((int)(x - OFF), base, c, small);
        x += step[c];
    }
    for (u32 y = 0, *p = points; y < 26; y++, p += WORDS) { if (text_x == TEXT_X) p[0] &= 0x000FFFFF; else { p[0] = p[1] = 0; p[2] &= 0x07FFFFFF; } p[7] &= sw ? 0xFFFF0000 : 0xFFFFFFFE; p[8] = 0; }
}
NOINLINE static void draw_line(u32 n, const u8 *s, u32 skip, u32 dots) {
    u32 sw = switches >> (n << 1) & 3, small = small_rows; wipe(); draw_text(s, skip, dots, sw, small);
    if (text_x == MENU_X && n && s[0] && side_at + n <= TAGS) { u32 t[2] = {tags[side_at + n - 1], 0}; draw_small(TEXT_X, 17, (const u8 *)t); }
    DRAWS(n, s); show(line_y(n), small ? BAND / 2 : BAND);
}
static void set_grey(u32 band, u32 text) { grey_bits = (grey_bits & ~(1u << band)) | text << band; unseen = 1; }
static u32 noted;                        // a message stands there
NOINLINE static void seen_now(void) {
    if (!unseen) return;
    u32 map[2] = {0, 0}; for (u32 i = 14; i; i--) map[i > 7] = map[i > 7] << 4 | place_of[i];
    unseen = 0; SHOW(pill_at, grey_bits | small_rows << 16 | alarm << 17 | noted << 19 | field << 20, switches, map[0], map[1], bar_top | bar_len << 8, tint | (yellow & 6) << 17);
}
enum { GREY_TEXT = 2, CHOSEN = 4, SWITCH = 8, IS_ON = 16 };
// What stands at each line's place, as a sum of its letters, so that only lines that change are drawn. EMPTY: nothing.
#define EMPTY 5381u
static u32 was[HIDDEN + 1]; static u8 whole[HIDDEN + 1], narrow[HIDDEN + 1]; static u8 moving_text[LETTERS];      // narrow: with room for a switch
static void forget(u32 n) { was[place_of[n]] = 0; }
NOINLINE static u32 sum_of(const u8 *s) { u32 h = EMPTY; while (*s) h = ((h << 5) + h) ^ *s++; return h; }
static void pill(u32 at) { pill_at = at; unseen = 1; }
NOINLINE static void line(u32 n, const u8 *s, u32 look) {
    u32 chosen = look & CHOSEN, w = width(s, small_rows ? small_step : large_step), sw = look >> 3, room = text_end(sw) - text_x, over = w > room ? w - room : 0, at = place_of[n], sum = sum_of(s);
    if (chosen && sw) sw ^= 2;
    record(n, s);
    u32 all = chosen && over;          // a chosen line starts whole and moves
    switches = (switches & ~(3u << (n << 1))) | sw << (n << 1);
    if (sum != was[at] || !sw != !narrow[at] || all || whole[at]) draw_line(n, s, 0, !all);
    was[at] = sum; narrow[at] = sw != 0; whole[at] = all; set_grey(n, look >> 1 & 1);
    if (all) { u32 i = 0; while ((moving_text[i] = s[i])) i++; }
    if (chosen) { pill(text_x == TEXT_X ? n : n | 16); moving = over; move_line = n; move_since = frame(); move_at = 0; }
}
// The title, with a short text at its right.
NOINLINE static void title_line(const u8 *s, const char *right) {
    record(CORNER_TEXT, STR(right)); if (!right[0]) { line(0, s, GREY_TEXT); return; }
    u32 sum = sum_of(s) + sum_of(STR(right)); record(0, s); set_grey(0, 1); if (sum == was[0]) return;
    was[0] = sum; kept = width(STR(right), small_step); wipe(); draw_text(s, 0, 1, 0, 1); draw_small(SWITCH_X + 10 - kept, 11, STR(right)); kept = 0; show(line_y(0), BAND / 2);
}
// The small lines from 1 to n move one up, or down: the one that comes in gets the hidden place, and the one that goes leaves its own.
NOINLINE static void scroll(u32 n, u32 up) {
    u32 from = up ? 1 : n, i, out = place_of[from];
    if (up) for (i = 1; i < n; i++) place_of[i] = place_of[i + 1]; else for (i = n; i > 1; i--) place_of[i] = place_of[i - 1];
    place_of[up ? n : 1] = place_of[HIDDEN]; place_of[HIDDEN] = out; moving = 0;
}
// Where the rows on the page from the first are in all of them.
#define ROWS 6u
#define SMALL_ROWS_SEEN 14u
static u32 seen = ROWS;                  // how many rows the page has
NOINLINE static u32 share(u32 a, u32 all) {      // a rows of all, in points of the bar's room
    u32 q = 0, r = 0;
    a = (a << 4) - (a << 1); __asm__ volatile("" : "+r"(a)); if (!small_rows) a <<= 1;
    for (u32 n = seen; n; n >>= 1, a <<= 1) { if (n & 1) r += a; __asm__ volatile("" : "+r"(r)); }       // there is no multiplier, and none is wanted here
    for (; r >= all; q++) { r -= all; __asm__ volatile("" : "+r"(r)); }
    return q;
}
NOINLINE static void bar(u32 from, u32 all) {
    u32 len = all > seen ? share(seen, all) : 0, first = small_rows ? 22 : 30, top = first + (all > seen ? share(from, all) : 0), end = first + share(1, 1);
    if (all > seen && len < 8) len = 8;
    if (top + len > end) top = end - len;
    if (top == bar_top && len == bar_len) return;
    bar_top = top; bar_len = len; unseen = 1;
}
// The lines that one step of a list needs are the one that comes in and the two whose pill changes. was_top, was_seen: the page before.
static u32 was_top, was_seen;
NOINLINE static u32 step_to(u32 top) {      // 1 when nothing has moved
    u32 same = top == was_top && seen == was_seen;
    while (not_seen()) { }              // else a line can be drawn where the screen still has another one
    if (small_rows && seen == was_seen && (top == was_top + 1 || top + 1 == was_top)) scroll(seen, top > was_top);
    was_top = top; was_seen = seen; return same;
}
static void no_pill(void) { pill(NO_PILL); moving = 0; }
// The chosen text moves when it is too long: one second still, a point every second frame, one second still, again.
NOINLINE static void move_text(void) {
    if (!moving) return;
    u32 t = frame() - move_since, round = 120 + (moving << 1), at;
    while (t >= round) { t -= round; move_since += round; }
    at = t < 60 ? 0 : (t - 60) >> 1; if (at > moving) at = moving;
    if (at != move_at) { move_at = at; draw_line(move_line, moving_text, at, 0); }
}
// Another height, left edge or size for the lines: they are drawn again, on black.
NOINLINE static void place(u32 by, u32 x, u32 small) {
    if (by == lifted && x == text_x && small == small_rows) return;
    for (u32 i = 0; i <= NOTE_2; i++) record(i, STR(""));
    record(CORNER_TEXT, STR(""));
    no_pill(); was_seen = 0; lifted = by; text_x = x; small_rows = small; field = yellow = tint = grey_bits = alarm = noted = switches = 0; seen_now(); while (not_seen()) { }       // so that no line is seen at the place of another
    volatile u32 *p = POINTS + 2 * WORDS; COST(224); for (u32 i = 0; i < 224 * WORDS; i++) *p++ = 0;
    u32 other = 0; for (u32 i = 0; i <= HIDDEN; i++) { other |= place_of[i] ^ i; place_of[i] = i; was[i] = EMPTY; whole[i] = narrow[i] = 0; }
    was[HIDDEN] = 0; unseen = 1; if (other) { seen_now(); while (not_seen()) { } }       // so that no new line is seen where the old list had another
}
static void lift(u32 by) { place(by, TEXT_X, 0); }
// colour: RED is for what went wrong or can't be, BLUE for what is good to know.
NOINLINE static void notes(const char *a, const char *b, u32 colour) {
    if (small_rows && a[0]) { if (move_line >= SMALL_ROWS_SEEN - 1) no_pill(); line(SMALL_ROWS_SEEN - 1, STR(""), 0); line(SMALL_ROWS_SEEN, STR(""), 0); }       // it takes the place of the last two lines
    noted = a[0] != 0; alarm = noted ? colour : 0; unseen = 1; record(NOTE_1, STR(a)); record(NOTE_2, STR(b)); if (!noted) return;
    wipe(); draw_small(TEXT_X, 9, STR(a)); draw_small(TEXT_X, 21, STR(b)); show(256, BAND);
}
// right: a text that ends where the switches do, if there is room for it.
NOINLINE static u32 bottom2(const char *s, const char *right) {
    record(BOTTOM_TEXT, STR(s)); record(RIGHT_TEXT, STR(""));
    u32 x = TEXT_X, from = 0; tint = 0; unseen = 1; wipe();
    for (; *s; s++) {                  // a capital on its own is a button: a white disc with the letter in black
        u8 one[2] = {(u8)*s, 0};
        if (*s >= 'A' && *s <= 'Y' && s[1] == ' ') { if (*s == 'X' ? yellow & 1 : *s == 'Y' ? yellow & 8 : 0) from = from ? from : x; else if (from && !tint) tint = x << 9 | from; draw_rows((int)x, 0, button_font[*s < 'X' ? *s - 'A' : *s - 'X' + 2], 11); x += 12; }
        else x = draw_small(x, 9, one);
    }
    u32 at = SWITCH_X + 10 - width(STR(right), small_step);
    u32 room = at >= x + 6;             // 0: there is none
    if (right[0] && room) { record(RIGHT_TEXT, STR(right)); draw_small(at, 9, STR(right)); }
    show(226, 12); return room;
}
static void bottom(const char *s) { bottom2(s, ""); }

// ---- the keys to type with, under six lines of a list and the line of what was typed
#define KEY_ROWS 4u
#define FIELD 8u
static const char key[KEY_ROWS][12] = {"1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"};
static const u8 key_count[] = {10, 10, 9, 7}, key_x[] = {13, 13, 25, 49};      // of the first one's place, 24 points wide
NOINLINE static void draw_keys(u32 r, u32 chosen) {      // chosen: its key in this row, or more than there are
    u32 x = key_x[r]; wipe();
    for (u32 i = 0; key[r][i]; i++, x += 24) {
        u32 c = letter((u8)key[r][i]), in = ((24 - small_step[c]) >> 1) + 1;
        if (i != chosen) { draw_letter((int)(x + in), 12, c, 1); continue; }
        u32 rows[16];
        for (u32 y = 0; y < 16; y++) { u32 end = y < 8 ? y : 15 - y; end = end < 4 ? 4 - end : 0; rows[y] = 0xFFFFF000u >> end & 0xFFFFF000u << end; }
        for (u32 y = 0; y < SMALL_ROWS; y++) rows[y + 12 - SMALL_BASE] &= ~((u32)small_font[c][y] << 24 >> (in - 2));
        draw_rows((int)(x + 2), 0, rows, 16);
    }
    show(140 + (r << 4) + (r << 2), 16);
}
NOINLINE static void draw_field(const u8 *s) {
    static const u32 bar_rows[] = {1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31, 1u << 31};
    record(FIELD, s); wipe(); draw_rows((int)draw_small(TEXT_X, 11, s) + 1, 2, bar_rows, 10); show(line_y(FIELD), BAND / 2); field = 1; pill(FIELD);
}
