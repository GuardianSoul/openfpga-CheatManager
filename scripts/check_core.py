#!/usr/bin/env python3
"""Check the hardware (rtl/) with its real program: check_core.py [--jobs N]   (Verilator)

The bench plays the Pocket (sim/tb_cheat_shell.cpp): one list is picked before the start and one later, cheats switched on,
saved by themselves, by B or by opening the Pocket's menu, one game opened again from the overview and switched off. The core's file must be exactly what the same steps give on the PC (check_program.py, which knows
the format on its own), and the picture must be the page as check_program.py draws it. Then planted faults, each of which must be found.
Pictures go to build/. When all is well, checked.sha256 gets the sums of these very files: build.py makes a package only of files that passed.
"""
import argparse, multiprocessing, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build as bc
import check_program as cc

VERILATOR = os.environ.get('VERILATOR') or shutil.which('verilator')
SYS, L1, L2 = '/Assets/cheats/common/playstation.system', '/Assets/cheats/common/playstation/Lost World (USA) [SLUS-00594].cht', '/Assets/cheats/common/playstation/b.txt'
PSX = cc.PLAYSTATION.file
LISTS = {SYS: cc.PLAYSTATION.text, L1: b'cheats = 16\r\ncheat0_desc = "Infinite Health"\r\ncheat0_code = "80012344 0063+80012348 0063"\r\n\r\ncheat1_desc = "All Weapons"\r\n'
         b'cheat1_code = "D00A1234 0100+800A1236 FFFF"\r\ncheat2_desc = "Slow"\r\ncheat2_code = "C2012345 0001"\r\n' + b''.join(b'cheat%d_desc = "More %d"\r\ncheat%d_code = "80012%03d 0001"\r\n' % (i, i, i, i) for i in range(3, 16) if i != 7) + b'cheat7_desc = "Slow too"\r\ncheat7_code = "C2012345 0001"\r\n', L2: b'[SCES_000.01]\n#Max Money\n8009ABCC E0FF\n#Lives\n30012345 0009\n'}
STEPS = [('pick', L1), cc.A, cc.DOWN, cc.A, cc.DOWN, cc.A, cc.B, ('pick', L2), cc.DOWN, cc.A, cc.WAIT | 60, cc.B, cc.DOWN]
OLD = 'b8a54ce'                 # 0.4.2: it read the picture's memory, which can only be written, so these pages had rubbish on them
END = [cc.A, cc.B, cc.X, cc.X]; PAGE = 6                     # a picture of the cheats before this step: a grey one is chosen, with the scroll bar; and one at the end
FAULTS = {'no-menu': ("{24'd0,look,in_menu,", "{24'd0,look,1'b0,"), 'no-sync': ('c1<={x<800', '// c1<={x<800'), 'no-hs': ('x>=828 && x<868', "1'b0"), 'no-vs': ('y>=725 && y<728', "1'b0"), 'no-de': ('{x<800 && y<720,', "{1'b0,"), 'line-short': ('{x<800 &&', '{x<799 &&'), 'slot-size': ("!id[3],1'b1}", "1'b0,1'b1}"), 'id-size': ("!id[3],1'b1}", "!id[3],1'b0}"), 'lanes': ('k==1 ? "1.hex"', 'k==1 ? "2.hex"'), 'byte-writes': ('&& !adr[18] && db_sel[k])', ')'), 'early-done': ("state==1 && !d_done", 'state==1'), 'high-bank': ("{14'h0800,ram_at}", "{15'h1000,ram_at[16:0]}"),
          'read-ahead': ('if (bridge_rd && !rd_1) b_rd_addr', 'b_rd_addr'), 'slot': ('pick_id<=slot_update_id;', "pick_id<=16'd9;"), 'error': ('err<=d_error;', "err<=0;"),
          'line-start': (": row_at+4'd9;", ": row_at+4'd8;"), 'band': ('in==27 ? ', 'in==26 ? '), 'pill-end': ('px<263-inset', 'px<263'), 'inset-rows': ("5'd25-in", "5'd24-in"), 'pill-round': ("5,6: inset=4'd2; 7,8", "5: inset=4'd2; 6,7,8"),
          'pill': ("pill<=db_dat[4:0]", "pill<=db_dat[2:0]+1"), 'pill-left': ("6'd53", "6'd52"), 'pill-wide': ("pill_v[4] ? ", "1'b0 ? "), 'grey-line': ('grey_v[line]', 'grey_v[0]'), 'list-line': ("small_in==13 ? ", "small_in==12 ? "), 'list-top': ("if (last_y) begin py<=0; row_at<=0; band<=15; in<=26; small_line<=0; small_in<=5'd24;", "if (last_y) begin py<=0; row_at<=0; band<=15; in<=26; small_line<=0; small_in<=5'd25;"), 'list-round': ("0: inset=4'd4;", "0: inset=4'd3;"), 'list-high': ("list ? line!=15 : in<26", 'in<26'), 'list-bottom': (" && small_line!=15)", ')'), 'red': ("24'hC00000", "24'h00C000"), 'red-top': ('band==6 && in==27', 'band==6 && in>=26'), 'red-end': ('band==7 && in<26)', 'band==7 && in<25)'), 'red-corner': ("in[2:0]-3'd5", "in[2:0]-3'd6"), 'red-always': ('box=|grey_v[18:17] &&', "box=1'b1 &&"), 'blue': ("24'h0050C0", "24'h0050C1"), 'blue-off': ('|grey_v[18:17]', 'grey_v[17]'), 'red-late': ('red2 ?', 'on_red ?'), 'list-none': ('list ? line!=15 :', "list ? 1'b1 :"), 'grey-on-pill': ('dim2<=dim1 && lit', 'dim2<=dim1 && (lit^on_pill)'), 'point': ("xs==2 ? 2'd0", "xs==3 ? 2'd0")}

# the switches, the scroll bar and the message, which the hardware draws
FAULTS |= {'switch-kind': ('(kind[1] | part[0])', "1'b1"), 'switch-row': ("small_in[3:0]-4'd2", "small_in[3:0]-4'd1"), 'switch-pill': ('dot<=lit^(on_pill && !grey_v[20])^on_bar', 'dot<=(word[bit1]^(on_pill && !grey_v[20])^on_bar)|lit'), 'switch-grey': ('dim2<=dim1 && lit', 'dim2<=dim1 && word[bit1]'), 'switch-line': ("switches_v[{line,1'b0}+:2]", 'switches_v[1:0]'), 'switch-hole': ('both==3 |', 'both==4 |'), 'switch-size': ('both>=3,', 'both>=2,'), 'bar-end': ("py<{1'b0,bar_v[7:0]}", "py<={1'b0,bar_v[7:0]}")}
# buttons while the card is slow, and a list that has moved
MOVING = {'queue-one': ("full=press_in==(press_out^5'd16)", 'full=waits'), 'queue-kept': ('if (db_dat[0]) press_out<=press_in; else if', 'if'), 'queue-held': ('down=key & ~key_1;', 'down=key;'), 'queue-order': ('press[press_out[3:0]][7:0]}', 'press[0][7:0]}'), 'map-line': ("map_v[{small_line[3:0],2'b00}+:4]", 'small_line+4\'d1'), 'map-hidden': ("at==15 ? 12'd2160", "at==15 ? 12'd2169"), 'note-place': ("? 12'd2304 :", "? 12'd2313 :"), 'note-always': ('note=grey_v[19] &&', "note=1'b1 &&"), 'bottom-place': ("next_y==226 ? 12'd2034", "next_y==226 ? 12'd2043"), 'look-never': ('&& !vs_s[2] && look)', "&& !vs_s[2] && 1'b0)")}
FAULTS |= MOVING
# the search and the options: the RAM for the CPU alone, the dark grey line that is typed in, and what is yellow
SEARCHING = {'high-bytes': ('&& adr[18] && db_sel[k])', '&& adr[18])'), 'high-low': ('&& !adr[18] && db_sel[k])', '&& db_sel[k])'), 'high-read': ('high ? h_q : a_q', 'a_q'), 'high-late': ('high<=adr[18]', 'high<=high^adr[18]'), 'field-white': ('(on_pill && !grey_v[20])', 'on_pill'), 'field-grey': ("field ? 24'h404040 : ", ''), 'field-bit': ('field<=on_pill && grey_v[20]', 'field<=on_pill && grey_v[0]'),
             'yellow-from': ('px>=tint_v[8:0]', 'px>tint_v[8:0]'), 'yellow-to': ('px<tint_v[17:9]', 'px<=tint_v[17:9]'), 'yellow-row': ('yellow1<=py>=226 ?', 'yellow1<=py>=234 ?'), 'yellow-pill': ('yellow2<=yellow1 && !on_pill', 'yellow2<=yellow1'), 'yellow-first': ('line==1 && tint_v[18]', '0'), 'yellow-second': ('line==2 && tint_v[19]', 'line==3 && tint_v[19]'), 'yellow-colour': ("24'hFFCC00 : 24'hFFFFFF", "24'hFFFFFF : 24'hFFFFFF"), 'yellow-late': ('{pill,grey,switches,map,bar,tint}', "{pill,grey,switches,map,bar,20'd0}")}
SEARCHING['flicker'] = ("if (up_for[b]==3'd5) key_1[b]<=1'b0;", "key_1[b]<=1'b0; if (0) ;"); SEARCHING['flicker-short'] = ("up_for[b]==3'd5", "up_for[b]==3'd0")
MOVING['high-low'] = FAULTS['high-low'] = SEARCHING.pop('high-low')      # it writes over the part of the program that B goes back to
FAULTS |= SEARCHING; FAULTS['held-raw'] = ("1: io_q<={16'd0,key_1[9:8],6'd0,key_1[7:0]};", '1: io_q<=keys;')
FIND = [cc.A, cc.DOWN, cc.DOWN, cc.Y, cc.DOWN, cc.RIGHT, cc.RIGHT, cc.RIGHT, cc.A, cc.UP, cc.UP, cc.RIGHT, cc.A], [cc.Y, cc.DOWN, cc.A], [cc.X, cc.A], [cc.DOWN, cc.A], [cc.X]     # "mo", and a picture after each of the five
QUEUED = [('pick', L1), cc.A, cc.WAIT | 60, cc.A, cc.DOWN, cc.A, cc.DOWN, cc.WAIT | 60]      # the four in the middle while the save is busy: they wait for its end
QUICK = [('pick', L1), cc.A] + [cc.DOWN] * 15 + [cc.WAIT | 60]


def drawn(screen):
    return cc.pixels(screen)


def case(tmp, name, fault, want, pages=None):
    d = tmp / name; src = d / 'src'; src.mkdir(parents=True)
    for f in bc.RTL.glob('*.*'): shutil.copy(f, src)
    if name == 'old': [(src / f'cheat_fw{k}.hex').write_bytes(subprocess.run(['git', 'show', f'{OLD}:rtl/cheat_fw{k}.hex'], cwd=bc.ROOT, capture_output=True, check=True).stdout) for k in range(4)]
    if fault: a, b = FAULTS[fault]; p = src / ('cheat_shell.sv' if fault in ('slot-size', 'id-size') else 'cheat_cpu.sv'); t = p.read_text(); assert t.count(a) == 1, fault; p.write_text(t.replace(a, b))
    (src / 'dt.v').write_text(bc.DATATABLE)
    b = subprocess.run([VERILATOR, '--cc', '--exe', '--build', '-j', '2', '-O3', '-CFLAGS', '-O2', '-Wno-fatal', '-Wno-lint', '-Wno-style', '--top-module', 'cheat_shell', '-Mdir', d / 'obj', *bc.verilog(src), bc.APF / 'common.v', src / 'dt.v', bc.ROOT / 'sim/tb_cheat_shell.cpp'], cwd=src, capture_output=True, text=True)
    if b.returncode: raise SystemExit(b.stderr[-3000:])
    if pages:                  # the pages whose lines stand higher: a card without lists, and one that is slow
        runs = [[f'put={SYS}={d}/s', 'ms=400', f'shot={d}/none.pgm'], [f'put={SYS}={d}/s', 'slow=3700', 'ms=3400', f'shot={d}/slow.pgm', 'ms=500', f'shot={d}/none2.pgm']]; (d / 's').write_bytes(LISTS[SYS])
        with ThreadPoolExecutor(2) as ex: rs = list(ex.map(lambda r: subprocess.run([d / 'obj/Vcheat_shell', *r], cwd=src, capture_output=True, text=True, timeout=600), runs))
        bad = [f'picture {n}' for n, w in (('none', pages[0]), ('slow', pages[1]), ('none2', pages[0])) if not (d / f'{n}.pgm').exists() or (d / f'{n}.pgm').read_bytes().split(b'\n', 1)[1] != w]
        for n in ('none', 'slow'): shutil.copy(d / f'{n}.pgm', bc.OUT / f'{n}-{name}.pgm')
        if bad or name == 'old' or any(r.returncode for r in rs): return ', '.join(bad), ''
    if name in ('good', 'no-menu'):        # a switch, then the Pocket's menu 60 ms later: saved long before the 750 ms of the save that comes by itself
        (d / 'q0').write_bytes(LISTS[SYS]); (d / 'q1').write_bytes(LISTS[L1])
        r = subprocess.run([d / 'obj/Vcheat_shell', f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400', f'key={cc.A}', 'ms=60', 'menu=1', 'ms=350', f'get={PSX}={d}/q.bin'], cwd=src, capture_output=True, text=True, timeout=600)
        if r.returncode or (d / 'q.bin').read_bytes() != want[4]: return 'not saved when the menu opens', ''
        if name == 'no-menu': return '', ''
    if name in ('good', 'list-none'):       # from the platforms to the games and back, each time later in a frame: the bench wants the last row black in all of them, also while a page is drawn
        (d / 'q0').write_bytes(LISTS[SYS]); (d / 'q1').write_bytes(LISTS[L1])
        r = subprocess.run([d / 'obj/Vcheat_shell', f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400', f'key={cc.A}', 'ms=1000'] + [f'key={cc.B}', 'ms=100'] * 2 + [x for i in range(8) for x in (f'shot={d}/large.pgm', f'ms={3 * i + 1}', f'key={cc.A}', 'ms=100', f'shot={d}/small.pgm', f'key={cc.B}', 'ms=100')], cwd=src, capture_output=True, text=True, timeout=600)
        large, small = ((d / f'{n}.pgm').read_bytes().split(b'\n', 1)[1] for n in ('large', 'small')); assert large == want[6] and small == want[7], 'other pages than meant'
        if r.returncode: return 'lit while a page is drawn: ' + r.stdout.splitlines()[-1], ''
        if name == 'list-none': return '', ''
    if name == 'good' or name in MOVING:    # a save on a slow card, with fifteen quick presses in it: one line each. Then back, with presses that come before the games are there, and a grey cheat with its message
        (d / 'q0').write_bytes(LISTS[SYS]); (d / 'q1').write_bytes(LISTS[L1]); up = [x for _ in range(13) for x in (f'key={cc.UP}', 'ms=12')]
        r = subprocess.run([d / 'obj/Vcheat_shell', f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400', f'key={cc.A}', 'ms=765', 'delay=60', *[f'key={cc.DOWN}'] * 15, 'ms=900', f'shot={d}/m0.pgm', f'get={PSX}={d}/m.bin', 'delay=0', *up, 'ms=150', f'shot={d}/m1.pgm', 'delay=30', f'key={cc.B}', f'key={cc.DOWN}', f'key={cc.A}', 'ms=500', f'shot={d}/m2.pgm'], cwd=src, capture_output=True, text=True, timeout=600)
        q = subprocess.run([d / 'obj/Vcheat_shell', f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400', f'key={cc.A}', 'ms=765', 'delay=60', 'ms=135', *[f'key={s}' for s in (cc.A, cc.DOWN, cc.A, cc.DOWN)], 'ms=2600', f'shot={d}/m3.pgm', f'get={PSX}={d}/m3.bin', 'delay=0', *[x for _ in range(12) for x in (f'key={cc.DOWN}', 'ms=60')], 'ms=150', f'shot={d}/m4.pgm'], cwd=src, capture_output=True, text=True, timeout=600)
        late = [f'picture {i} of the presses that waited' for i in (3, 4) if q.returncode or (d / f'm{i}.pgm').read_bytes().split(b'\n', 1)[1] != want[15 + i]] + ['file of the presses that waited'] * (q.returncode != 0 or (d / 'm3.bin').read_bytes() != want[20])
        bad = late + [f'picture {i} of the moving list' for i in range(3) if r.returncode or (d / f'm{i}.pgm').read_bytes().split(b'\n', 1)[1] != want[8 + i]] + ['file'] * (r.returncode != 0 or (d / 'm.bin').read_bytes() != want[11])
        if (d / 'm0.pgm').exists(): [shutil.copy(d / f'm{i}.pgm', bc.OUT / f'm{i}-{name}.pgm') for i in range(3) if (d / f'm{i}.pgm').exists()]
        if bad or name in MOVING: return ', '.join(bad), ''
    if name in ('good', 'held-raw'):         # a button that is held repeats, also when its contact flickers: as far down as with four to six presses
        (d / 'q0').write_bytes(LISTS[SYS]); (d / 'q1').write_bytes(LISTS[L1]); a = [f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400', f'key={cc.A}', 'ms=400']
        runs = [[f'long={cc.DOWN}', 'ms=150', f'shot={d}/h0.pgm']] + [[f'key={cc.DOWN}', 'ms=60'] * n + ['ms=150', f'shot={d}/h{n}.pgm'] for n in (1, 4, 5, 6)]
        with ThreadPoolExecutor(3) as ex: rs = list(ex.map(lambda r: subprocess.run([d / 'obj/Vcheat_shell', *a, *r], cwd=src, capture_output=True, text=True, timeout=600), runs))
        if any(r.returncode for r in rs): return 'the held button stops', ''
        h = {n: (d / f'h{n}.pgm').read_bytes().split(b'\n', 1)[1][60 * 800:640 * 800] for n in (0, 1, 4, 5, 6)}      # only the list: "Saved." comes at its own time
        assert len({h[n] for n in (1, 4, 5, 6)}) == 4, 'the presses look the same'
        if h[0] not in (h[4], h[5], h[6]): return 'a held button does not repeat', ''
        if name == 'held-raw': return '', ''
    if name == 'good' or name in SEARCHING:
        (d / 'q0').write_bytes(LISTS[SYS]); (d / 'q1').write_bytes(LISTS[L1]); a = [f'put={SYS}={d}/q0', f'put={L1}={d}/q1', f'first={L1}', 'ms=400']
        for i, part in enumerate(FIND): a += [x for s in part for x in (f'hold={s}' if i == 4 else f'key={s}', 'ms=150')] + [f'shot={d}/f{i}.pgm']
        try: r = subprocess.run([d / 'obj/Vcheat_shell', *a, 'ms=900', f'get={PSX}={d}/f.bin'], cwd=src, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired: return 'hangs', ''
        bad = [f'picture {i} of the search' for i in range(5) if not (d / f'f{i}.pgm').exists() or (d / f'f{i}.pgm').read_bytes().split(b'\n', 1)[1] != want[12 + i]] + ['file'] * (not (d / 'f.bin').exists() or (d / 'f.bin').read_bytes() != want[17])
        [shutil.copy(d / f'f{i}.pgm', bc.OUT / f'f{i}-{name}.pgm') for i in range(5) if (d / f'f{i}.pgm').exists()]
        if bad or name in SEARCHING: return ', '.join(bad), ''
    a = []
    for i, (p, data) in enumerate(LISTS.items()): (d / f'l{i}').write_bytes(data); a.append(f'put={p}={d}/l{i}')
    a += [f'first={L1}', 'ms=400']
    for i, s in enumerate(STEPS[1:], 1):
        if i == PAGE: a.append(f'shot={d}/page.pgm')
        a += [f'{s[0]}={s[1]}', 'ms=250'] if isinstance(s, tuple) else ['ms=1000'] if s == cc.WAIT | 60 else [f'key={s}', 'ms=250' if s == cc.B else 'ms=150']
    a += [f'get={PSX}={d}/1.bin', f'shot={d}/shot.pgm'] + [x for s in END for x in (f'key={s}', 'ms=250')] + [f'get={PSX}={d}/2.bin', f'key={cc.B}', 'ms=250', f'shot={d}/platforms.pgm']
    try: r = subprocess.run([d / 'obj/Vcheat_shell', *a], cwd=src, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired: return 'hangs', ''
    if r.returncode: return f'stops with {r.returncode}: ' + (r.stdout.splitlines() or [''])[-1], ''
    bad = [n for n, w in (('1.bin', want[0]), ('2.bin', want[1])) if (d / n).read_bytes() != w]
    for n, w in (('page', want[2]), ('shot', want[3]), ('platforms', want[5])):
        if (d / f'{n}.pgm').read_bytes().split(b'\n', 1)[1] != w: bad.append(f'picture {n}')
    shutil.copy(d / 'shot.pgm', bc.OUT / f'shot-{name}.pgm'); shutil.copy(d / 'page.pgm', bc.OUT / f'page-{name}.pgm'); shutil.copy(d / 'platforms.pgm', bc.OUT / f'platforms-{name}.pgm')
    return ', '.join(bad), r.stdout.splitlines()[-1] if r.stdout else ''


def slow_card(k, kind, name): return (220 if k == 0 else 0, 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--jobs', type=int, default=2); ap.add_argument('--only', default='', help='these faults, with commas; nothing is written then'); a = ap.parse_args()
    if not VERILATOR: raise SystemExit('verilator is needed (or set VERILATOR)')
    bc.firmware(check=True); bc.OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=bc.OUT) as d:
        d = Path(d); lib = cc.build(d)
        c1, pages, last, _ = cc.run(lib, {}, STEPS, LISTS, None, None, True); c2, _, _, _ = cc.run(lib, {}, STEPS + END, LISTS, None, None, True)
        g1, g2 = cc.parse(c1[PSX]), cc.parse(c2[PSX]); assert sorted(g1) == ['SCES_000.01', 'SLUS_005.94'] and len(g1['SLUS_005.94'][0]) == 4 and len(g2) == 1, (g1, g2)
        want = (c1[PSX], c2[PSX], drawn(pages[PAGE - 1]), drawn(last), cc.run(lib, {}, [('pick', L1), cc.A, ('menu', 1), 0], LISTS, None, None, True)[0][PSX], drawn(cc.run(lib, {}, STEPS + END + [cc.B], LISTS, None, None, True)[2]),
                *(drawn(cc.run(lib, {}, [('pick', L1), cc.A, cc.WAIT | 60, cc.B, cc.B, *more], {SYS: LISTS[SYS], L1: LISTS[L1]}, None, None, True)[2]) for more in ((), (cc.A,)))); q = [cc.run(lib, {}, QUICK + more, {SYS: LISTS[SYS], L1: LISTS[L1]}, None, None, True) for more in ([], [cc.UP] * 13, [cc.UP] * 13 + [cc.B])]; want += (*(drawn(x[2]) for x in q), q[0][0][PSX]); assert q[1][2].note[0]; f = [cc.run(lib, {}, [('pick', L1)] + sum(FIND[:i + 1], []) + [cc.WAIT | 60] * (i == 4), {SYS: LISTS[SYS], L1: LISTS[L1]}, None, None, True) for i in range(5)]; want += (*(drawn(x[2]) for x in f), f[4][0][PSX]); e = [cc.run(lib, {}, QUEUED + more, {SYS: LISTS[SYS], L1: LISTS[L1]}, None, None, True) for more in ([], [cc.DOWN] * 12)]; want += (*(drawn(x[2]) for x in e), e[0][0][PSX]); assert f[0][2].line[8] == 'Search:  mo' and f[1][2].line[0] == 'Search:  mo' and f[1][2].yellow == (False, 0, 0, True) and f[3][2].yellow == (False, 1, 1, False) and f[4][2].yellow[0]; assert pages[PAGE - 1].bar[1] and pages[PAGE - 1].bottom == 'X Options   Y Search   B Back'
        _, _, none, _ = cc.run(lib, {}, [0], {SYS: LISTS[SYS]}); _, slow, _, _ = cc.run(lib, {}, [0], {SYS: LISTS[SYS]}, None, None, False, False, slow_card)
        two = drawn(none), drawn(slow[0]); assert none.line[0] == 'No cheats found' and slow[0].note[0].startswith('The SD card is slow')
        chosen = [f for f in a.only.split(',') if f] or list(FAULTS); assert set(chosen) <= set(FAULTS), 'no such fault'
        old, _ = case(d, 'old', None, want, two); print(f'fault old: {"caught: " + old if old else "NOT CAUGHT"}', flush=True); assert old
        res, note = case(d, 'good', None, want, two); print(f'core against the PC: {res + " WRONG" if res else "file three times and six pictures, 0 wrong"} ({note})', flush=True); fail = bool(res)
        if not fail:
            with ThreadPoolExecutor(a.jobs) as ex:
                for f, (r, n) in zip(chosen, ex.map(lambda f: case(d, f, f, want), chosen)): print(f'fault {f}: {"caught: " + r if r else "NOT CAUGHT"}', flush=True); fail |= not r
    if not fail and not a.only: (bc.ROOT / 'checked.sha256').write_text(bc.hardware_sums())
    print('FAIL' if fail else 'PASS'); return fail


if __name__ == '__main__': multiprocessing.set_start_method('fork'); sys.exit(main())
