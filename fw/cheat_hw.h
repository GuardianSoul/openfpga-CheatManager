// SPDX-License-Identifier: MIT
// The cheat core's hardware for its program (cheat_cpu.sv). The bench (scripts/check_program.py) has its own.
#pragma once
#define IO     ((volatile u32 *)0x80000000)
#define POINTS ((volatile u32 *)0xC0000000)
// How the page looks, seen all at once from the next picture on (docs: cheat_cpu.sv)
#define HIGH __attribute__((section(".high")))       // in the RAM that APF can't reach
#define SHOW(pill, grey, switches, map0, map1, bar, tint) (IO[13] = (tint), IO[7] = (grey), IO[9] = (switches), IO[10] = (map0), IO[11] = (map1), IO[12] = (bar), IO[6] = (pill))
static u32 not_seen(void) { return IO[0] & 128u; }        // the last SHOW
#define COST(rows)
#define DRAWS(n, s)
#define ST_BUSY 8u
#define ST_READY 16u
#define ST_PICKED 32u
#define ST_MENU 64u
static int ready(void) { return (IO[0] & ST_READY) != 0; }
static u32 in_menu(void) { return IO[0] & ST_MENU; }      // the Pocket's own menu is open
static u32 buttons(void) { return IO[1] & 0xC0FF; }                           // down now
static u32 press(void) { u32 p = IO[8]; return p >> 31 ? p & 0xFFFF : 0; }   // the first press the program hasn't had yet: the hardware keeps them, whatever the program is doing
static u32 press_waits(void) { return IO[8] >> 31; }
static void next_press(void) { IO[8] = 0; }
static void no_presses(void) { IO[8] = 1; }
static u32 frame(void) { return IO[4]; }
// a file picked in the Pocket's menu: its slot, else 0
static u32 picked(u32 *size) { if (!(IO[0] & ST_PICKED)) return 0; u32 s = IO[2]; *size = IO[3]; IO[5] = 0; return s; }
// The size of the file in a slot, from APF's table, which follows every pick and open; 0 = none.
static u32 slot_size(u32 slot) { IO[1] = slot; return IO[5]; }
static void forget_pick(void) { IO[5] = 0; }
// One APF command on the RAM at ram, and how it stands: ST_BUSY, or its result code in the low bits.
static void command(u32 kind, u32 slot, u32 off, volatile void *ram, u32 len) { IO[1] = slot; IO[2] = off; IO[3] = (u32)ram; IO[4] = len; IO[0] = kind; }
static u32 status(void) { return IO[0]; }
static void pause(u32 n) { u32 t = frame(); while (frame() - t < n) ; }
