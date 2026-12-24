// SPDX-License-Identifier: MIT
// The cheat core's hardware on a PC, for scripts/check_program.py: a script of button presses and a made-up SD card.
#include <setjmp.h>
#include <string.h>
u32 (*host_apf)(u32 kind, u32 slot, u32 off, void *ram, u32 len);
u32 (*host_input)(u32 *size);          // next step: buttons, 1 << 16 | slot for a picked file, 1 << 30 | frames to wait, or 1 << 31 at the end
u32 host_points[2560], host_pill, host_grey, host_switches, host_map[2], host_bar, host_tint, host_opened; u32 (*host_size)(u32 slot);     // host_opened: APF tells of an open as it does of a pick
#define POINTS host_points
u32 host_slow, host_crossed; static u32 going;
static jmp_buf done; static u32 pending, psize, nframe;
u32 host_menu; static u32 in_menu(void) { return host_menu; }
static int ready(void) { return 1; }
static u32 slot_size(u32 slot) { return host_size(slot); }
static void forget_pick(void) { host_opened = 0; }
// With host_timed the time runs: every row drawn, every look and every command costs some, and the presses come at their own times, as on a Pocket.
u32 host_timed, host_row_us = 60, host_card_us, host_presses; struct { u32 at, end, keys, taken, dropped; } host_press[64];      // us
struct { u32 at; u8 title[256], bottom[256], right[256]; } host_seen[512]; u32 host_seens; static u32 us, seen_at;
#define COST(rows) (us += (rows) * host_row_us)
// host_torn: a line was drawn at a place where the screen still showed another one.
u32 host_torn; static u32 old_map[2]; extern u32 small_rows; extern u8 host_line[20][256]; static u8 texts[2][20][256];      // what the lines say on the screen, and with the last SHOW
static void host_draws(const u8 *place, u32 at, const u8 *s) {
    u32 old = us < seen_at; const u32 *map = old ? old_map : host_map;
    if (host_timed && small_rows) for (u32 i = 1; i < 15; i++) if ((map[i > 7] >> ((i > 7 ? i - 8 : i - 1) << 2) & 15) == at && place[i] != at && strcmp((const char *)s, (const char *)texts[!old][i])) host_torn = 1;
}
#define DRAWS(n, s) host_draws(place_of, place_of[n], s)
static void host_keep(void) { if (us >= seen_at) { old_map[0] = host_map[0]; old_map[1] = host_map[1]; memcpy(texts[0], texts[1], sizeof texts[0]); } memcpy(texts[1], host_line, sizeof texts[1]); }
static u32 frame(void) { return host_timed ? us / 16667 : nframe; }
static u32 not_seen(void) { if (!host_timed || us >= seen_at) return 0; us += 50; return 1; }
static void host_look(void);
#define HIGH
#define SHOW(pill, grey, switches, map0, map1, bar, tint) (host_keep(), host_tint = (tint), host_pill = (pill), host_grey = (grey), host_switches = (switches), host_map[0] = (map0), host_map[1] = (map1), host_bar = (bar), seen_at = (us / 16667 + 1) * 16667, host_look())
static u32 step(void) { if (!pending) { pending = host_input(&psize); if (pending >> 31) longjmp(done, 1); } return pending; }
static u32 picked(u32 *size) {
    if (host_timed) { if (host_opened) { *size = host_opened; host_opened = 0; return 1; } return 0; }
    if (host_opened) { *size = host_opened; host_opened = 0; return 1; }
    u32 p = step(); if (p >> 30 || !(p >> 16)) return 0; pending = 0; *size = psize; return p & 0xFFFF; }
static u32 buttons(void) {
    if (!host_timed) return 0;
    for (u32 i = 0; i < host_presses; i++) if (us >= host_press[i].at && us < host_press[i].end) return host_press[i].keys;
    return 0;
}
static u32 host_first(void) { u32 i = 0; while (i < host_presses && (host_press[i].taken || host_press[i].dropped)) i++; return i; }
u32 host_during;                       // a button during a command
static void next_press(void) { if (host_during && !host_timed) host_during = 0; else if (host_timed) host_press[host_first()].taken = us; else pending = 0; }
static void no_presses(void) { if (host_timed) for (u32 i = 0; i < host_presses; i++) if (host_press[i].at <= us && !host_press[i].taken && !host_press[i].dropped) host_press[i].dropped = us; }
static u32 last_us;
static u32 press(void) {
    if (host_timed) {
        us += 100; u32 i = host_first(); if (i < host_presses) { last_us = us > host_press[i].end ? us : host_press[i].end; return host_press[i].at <= us ? host_press[i].keys : 0; }
        if (us > last_us + 3000000 + 100 * host_card_us) longjmp(done, 1);
        return 0;
    }
    if (host_during) return host_during;
    if (going || saving) return 0;
    u32 p = step();
    if (p >> 30) { nframe += p & 0xFFFFFF; pending = 0; return 0; }
    if (p >> 16) return 0;                      // a pick waits for the first page
    return p;
}
static u32 press_waits(void) { if (!host_timed) return 0; us += 20; u32 i = host_first(); return i < host_presses && host_press[i].at <= us; }
// A command takes host_slow frames; host_crossed: one began before the one before it had ended.
#define ST_BUSY 8u
static u32 cmd[4], waits; static void *cmd_ram; static u32 ready_at;
static void command(u32 kind, u32 slot, u32 off, volatile void *ram, u32 len) { host_crossed |= going; going = 1; waits = host_slow; host_slow = 0; cmd[0] = kind; cmd[1] = slot; cmd[2] = off; cmd[3] = len; cmd_ram = (void *)ram; if (host_timed) ready_at = us + host_card_us; }
static u32 status(void) { if (host_timed && us < ready_at) { us += 100; return ST_BUSY; } if (waits) { waits--; nframe++; return ST_BUSY; } going = 0; return host_apf(cmd[0], cmd[1], cmd[2], cmd_ram, cmd[3]); }
static void pause(u32 n) { nframe += n; us += n * 16667; }
extern u8 host_line[20][256];           // the title is 0, the text at the bottom's right 17, the bottom line 18
static void host_look(void) {
    if (!host_timed || host_seens == 512) return;
    host_seen[host_seens].at = seen_at; for (u32 i = 0; i < 256; i++) { host_seen[host_seens].title[i] = host_line[0][i]; host_seen[host_seens].bottom[i] = host_line[18][i]; host_seen[host_seens].right[i] = host_line[17][i]; }
    host_seens++;
}
void cheats_main(void);
void host_run(void) { if (!setjmp(done)) cheats_main(); }
