// SPDX-License-Identifier: MIT
// The Pocket's side of the cheat core (scripts/check_core.py): APF's command protocol and bridge timing (a read's data
// is taken before its bridge_rd pulse, so it is the word of the read before), files in memory, buttons, the picture.
#include "Vcheat_shell.h"
#include "verilated.h"
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>
typedef uint32_t u32; typedef std::vector<uint8_t> bytes;
static Vcheat_shell *t; static uint64_t now; static int phase;
static std::vector<uint8_t> pix, last; static bool vs1, logged; static int frames;
// what the Pocket needs of a frame: 720 lines of 800 pixels, a line sync for each of the 750 lines, never beside a pixel, one frame sync
static int run_de, lines, short_lines, line_syncs, beside, bad_frames; static bool hs1;
double sc_time_stamp() { return now; }
static void tick() {                 // 74.25 MHz, and the picture at half of it (40.5 on the Pocket)
    t->clk = 0; t->eval(); t->clk = 1; t->eval(); now++;
    if (++phase == 2) { phase = 0; t->video_clk = 1; t->eval(); t->video_clk = 0; t->eval();
        if (t->de) { pix.push_back((t->rgb >> 16) == (t->rgb & 255) * 1u && (t->rgb >> 8 & 255) == (t->rgb & 255) ? t->rgb & 255 : t->rgb == 0xC00000 ? 192 : t->rgb == 0x0050C0 ? 64 : t->rgb == 0xFFCC00 ? 200 : 2);      // the red, the blue, the yellow; 2: a colour that isn't there
            run_de++; beside += t->hs || t->vs; } else if (run_de) { lines++; short_lines += run_de != 800; run_de = 0; }
        line_syncs += t->hs && !hs1; hs1 = t->hs;
        if (t->vs && !vs1) {
            if (frames && (lines != 720 || short_lines || line_syncs != 750 || beside)) { if (!bad_frames++) printf("frame %d: %d lines, %d of another length, %d line syncs, %d beside pixels\n", frames, lines, short_lines, line_syncs, beside); }
            lines = short_lines = line_syncs = beside = 0;
        }
        if (t->vs && !vs1 && frames && pix.size() == 720 * 800) {         // no text and no pill ever stands on the last row, also while a page is being drawn
            int lit = 0; for (size_t i = 717 * 800; i < pix.size(); i++) lit += pix[i] != 0;
            if (lit && !bad_frames++) printf("frame %d: %d pixels lit on the last row\n", frames, lit);
        }
        if (t->vs && !vs1) { if (logged && pix != last) printf("%.1f picture\n", now / 74250.0); last = pix; pix.clear(); frames++; } vs1 = t->vs; }
}
static void wait(int n) { while (n--) tick(); }
static u32 swap(u32 x) { return __builtin_bswap32(x); }
static u32 rd1(u32 a) { t->bridge_addr = a; wait(5); u32 d = t->bridge_rd_data; t->bridge_rd = 1; tick(); t->bridge_rd = 0; wait(3); return d; }
static u32 rd(u32 a) { rd1(a); return rd1(a); }
static void wr(u32 a, u32 d) { t->bridge_addr = a; t->bridge_wr_data = d; wait(3); t->bridge_wr = 1; tick(); t->bridge_wr = 0; wait(4); }
// command registers are big-endian numbers; the bridge swaps every word (bridge_endian_little)
static u32 reg(u32 a) { return swap(rd(a)); }
static void setreg(u32 a, u32 d) { wr(a, swap(d)); }
static void host(u32 cmd, u32 p0 = 0, u32 p1 = 0) { setreg(0xF8000020, p0); setreg(0xF8000024, p1); setreg(0xF8000000, 0x434D0000 | cmd); while (reg(0xF8000000) >> 16 != 0x4F4B) wait(50); }
static bytes from_core(u32 a, u32 n) { bytes b; rd1(a); for (u32 i = 4; i <= n + 3; i += 4) { u32 d = rd1(a + i); for (int k = 0; k < 4; k++) b.push_back(d >> 8 * k); } b.resize(n); return b; }
static void to_core(u32 a, const uint8_t *p, u32 n) { for (u32 i = 0; i < n; i += 4) { u32 d = 0; for (int k = 0; k < 4; k++) if (i + k < n) d |= p[i + k] << 8 * k; wr(a + i, d); } }
static std::map<std::string, bytes> card; static std::map<u32, std::string> slots; static int commands; static u32 told;
static void table(u32 s) { u32 i = s == 10 ? 0 : 1; setreg(0xF8002000 + 8 * i, s); setreg(0xF8002004 + 8 * i, card[slots[s]].size()); }
static double slow, delay;          // ms the next command takes, and every one; the log says when the picture changes
static void serve() {
    static int idle; static uint64_t until; static u32 held; if (++idle < 400) return; idle = 0;
    if (now < until) return;
    u32 c = held ? held : reg(0xF8001000); if (c >> 16 != 0x636D) return;
    if (!held) { setreg(0xF8001000, 0x62750000 | (c & 0xFFFF)); wait(300); if (slow || delay) { held = c; until = now + (slow ? slow : delay) * 74250; slow = 0; return; } }
    held = 0;
    u32 k = c & 0xFFFF, s = reg(0xF8001020) & 0xFFFF, p = reg(0xF8001024), a = reg(0xF8001028), n = reg(0xF800102C), e = 0;
    if (k == 0x140) { }
    else if (k == 0x192) {
        bytes b = from_core(p, 264); std::string name = (char *)b.data(); u32 fl, size; memcpy(&fl, &b[256], 4); memcpy(&size, &b[260], 4); fl = swap(fl); size = swap(size);          // numbers: the high byte first
        if (!card.count(name)) { if (fl & 1) { card[name]; e = 1; } else e = 3; }
        if (e < 2) { if (fl & 2) card[name].resize(size, 0xA5); slots[s] = name; told = s; }
    } else if (!slots.count(s)) e = 1;
    else if (k == 0x190) { bytes b(256); memcpy(b.data(), slots[s].c_str(), slots[s].size()); to_core(p, b.data(), 256); }
    else { bytes &f = card[slots[s]];
        if (p + n > f.size() || n & 3) e = 2;
        else if (k == 0x180) to_core(a, &f[p], n);
        else if (k == 0x184) { bytes b = from_core(a, n); memcpy(&f[p], b.data(), n); } }
    commands++; if (logged) printf("%.1f ", now / 74250.0); printf("cmd %04x slot %u off %u len %u -> %u\n", k, s, p, n, e);
    if (told) table(told);
    setreg(0xF8001000, 0x6F6B0000 | e);
    if (told) { u32 s = told; told = 0; wait(2000); host(0x8A, s, card[slots[s]].size()); }          // as after a pick
}
static void run(double ms) { for (uint64_t end = now + ms * 74250; now < end;) { tick(); serve(); } }
// A button as on a Pocket: its contact flickers when it goes down and when it is let go. Nobody presses the same one again within 22 ms.
static void button(u32 n, double ms) {
    static std::map<u32, uint64_t> up; if (up.count(n) && now < up[n] + 22 * 74250) run((up[n] + 22 * 74250 - now) / 74250.0);
    for (double x : {1.0, -1.0, ms, -1.0, 1.0}) { t->keys = (x > 0 ? n : 0) | 0x10000000; run(x > 0 ? x : -x); }
    t->keys = 0x10000000; up[n] = now;
}
static bytes load(const char *p) { std::ifstream f(p, std::ios::binary); std::stringstream s; s << f.rdbuf(); std::string x = s.str(); return bytes(x.begin(), x.end()); }
// arguments: put=CARD_PATH=FILE get=CARD_PATH=FILE key=N first=CARD_PATH (picked before the start) pick=CARD_PATH menu=0|1 ms=N slow=N delay=N keys=N (held until the next) log=1 shot=FILE
int main(int argc, char **argv) {
    setvbuf(stdout, 0, _IOLBF, 0); Verilated::commandArgs(argc, argv); t = new Vcheat_shell; t->video_reset = 1; wait(20); t->video_reset = 0; t->power_reset_n = 0; wait(300); t->power_reset_n = 1; wait(100);
    for (int i = 1; i < argc; i++) { std::string s = argv[i]; if (s.rfind("put=", 0)) continue; size_t q = s.find('=', 4); card[s.substr(4, q - 4)] = load(s.c_str() + q + 1); }
    for (int i = 1; i < argc; i++) if (!strncmp(argv[i], "first=", 6)) { slots[10] = argv[i] + 6; table(10); }
    host(0x10); host(0x8F); host(0x11);
    for (int i = 1; i < argc; i++) {
        std::string s = argv[i], k = s.substr(0, s.find('=')), v = s.substr(s.find('=') + 1);
        if (k == "ms") run(atof(v.c_str()));
        else if (k == "key") { button(atoi(v.c_str()), 1); run(3); }
        else if (k == "hold") button(atoi(v.c_str()), 120);      // let go when the next page is there
        else if (k == "long") { u32 n = atoi(v.c_str()) | 0x10000000; for (int j = 0; j < 6; j++) { t->keys = n; run(99); t->keys = 0x10000000; run(1); } }      // long enough to repeat, with a contact that flickers all the time
        else if (k == "pick") { u32 n = 10; host(0xB0, 1); run(1); slots[n] = v; table(n); host(0x8A, n, card[v].size()); host(0xB0, 0); }
        else if (k == "menu") host(0xB0, atoi(v.c_str()));
        else if (k == "first") { }
        else if (k == "keys") { t->keys = atoi(v.c_str()) | 0x10000000; if (logged) printf("%.1f keys %s\n", now / 74250.0, v.c_str()); }
        else if (k == "delay") delay = atof(v.c_str());
        else if (k == "log") logged = true;
        else if (k == "slow") slow = atof(v.c_str());
        else if (k == "get") { size_t q = v.find('='); std::string p = v.substr(0, q); std::ofstream f(v.substr(q + 1), std::ios::binary); if (card.count(p)) f.write((char *)card[p].data(), card[p].size()); }
        else if (k == "shot") { int f0 = frames; uint64_t until = now + 200 * 74250; while (frames < f0 + 2) { tick(); serve(); if (now > until) { printf("no picture\n"); return 3; } } std::ofstream f(v, std::ios::binary); f << "P5 800 " << last.size() / 800 << " 255\n"; f.write((char *)last.data(), last.size()); }
    }
    if (bad_frames || frames < 3) { printf("%d of %d frames are wrong\n", bad_frames, frames); return 4; }
    printf("done: %d commands, %.1f ms\n", commands, now / 74250.0); return 0;
}
