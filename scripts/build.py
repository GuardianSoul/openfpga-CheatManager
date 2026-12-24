#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Cheat Manager contributors
"""Build the Cheat Manager core for the Analogue Pocket.

  build.py firmware [--check]      rebuild rtl/cheat_fw0-3.hex from fw/ (clang with riscv32, lld, llvm-objcopy)
  build.py prepare  DIR            write the Quartus project (no Quartus run)
  build.py fit      DIR SEED MODE  prepare, then map (MODE map) or map, fit, sta and asm (MODE fit)
  build.py package  PROJECT OUT    the SD card's files and a zip from a fitted project
"""
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RTL, APF, SERV, OUT = ROOT / 'rtl', ROOT / 'third_party/apf', ROOT / 'third_party/serv', ROOT / 'build'
VERSION, DATE = '0.5.0', '2026-12-24'


def verilog(rtl=RTL): return [rtl / 'cheat_shell.sv', rtl / 'cheat_cpu.sv', APF / 'core_bridge_cmd.v'] + sorted(SERV.glob('*.v'))


def held(f=ROOT / 'fw/cheats.c'):
    """how many cheats of a list the program holds, and the bytes for their names and codes"""
    return tuple(int(re.search(k + r'(\d+)', f.read_text())[1]) for k in ('MAX_CHEATS ', 'define ROOM '))


def same_limits():       # the plugin is a repository of its own once published
    f = ROOT / 'plugin/src/fill.rs'; text = f.read_text() if f.exists() else ''
    if text: assert held() == tuple(int(re.search(k + r': usize = (\d+)', text)[1]) for k in ('CHEATS_HELD', 'ROOM_HELD')), 'plugin/src/fill.rs has other limits than fw/cheats.c'


def firmware(check=False):
    same_limits()
    if never_written(): raise SystemExit('read but never written:\n' + '\n'.join(never_written()))
    if not shutil.which('clang') or not shutil.which('llvm-objcopy'): raise SystemExit('clang and llvm-objcopy are needed')
    with tempfile.TemporaryDirectory() as d:
        elf, img, fw = Path(d) / 'fw.elf', Path(d) / 'fw.bin', ROOT / 'fw'
        subprocess.run(['clang', '--target=riscv32-unknown-elf', '-march=rv32i', '-mabi=ilp32', '-Os', '-ffreestanding', '-fno-builtin', '-nostdlib', '-mrelax', '-msmall-data-limit=0', '-fuse-ld=lld',
                        '-Wall', '-Werror', f'-Wl,-T,{fw}/link.ld', '-Wl,--gc-sections', '-ffunction-sections', '-o', elf, fw / 'start.S', fw / 'cheats.c'], check=True)
        subprocess.run(['llvm-objcopy', '-O', 'binary', elf, img], check=True); data = img.read_bytes()
    assert len(data) <= 1 << 18; used = len(data); data = data.ljust(1 << 18, b'\0')
    for lane in range(4):
        text = '\n'.join(f'{b:02x}' for b in data[lane::4]) + '\n'; p = RTL / f'cheat_fw{lane}.hex'
        if check: assert p.read_text() == text, f'{p.name} is not the program in fw/: run build.py firmware'
        else: p.write_text(text)
    return used


SDC = '''
# The picture's clock: only the picture's RAM and slow flags cross to the CPU's clock.
set_clock_groups -asynchronous -group [get_clocks {*video_pll*}] -group [remove_from_collection [all_clocks] [get_clocks {*video_pll*}]]
'''


def prepare(d, seed=1):
    d = Path(d).resolve(); (d / 'apf').mkdir(parents=True, exist_ok=True)
    (d / 'apf/build_id.mif').write_text('WIDTH=32;\nDEPTH=256;\nADDRESS_RADIX=HEX;\nDATA_RADIX=HEX;\nCONTENT BEGIN\n[00..FF] : 00000000;\n00 : 43485431;\nEND;\n')
    hexes = [RTL / f'cheat_fw{i}.hex' for i in range(4)]
    for h in hexes: shutil.copy(h, d)
    files = [APF / n for n in ('apf_top.v', 'common.v', 'io_bridge_peripheral.v', 'io_pad_controller.v', 'mf_ddio_bidir_12.v', 'mf_datatable.v', 'sound_i2s.sv', 'mf_audio_pll.v', 'mf_audio_pll_0002.v')] + [RTL / 'core_top.sv'] + verilog()
    qsf = [l for l in (APF / 'pocket_pins.tcl').read_text().splitlines() if l.startswith('set_')]
    qsf += [f'set_global_assignment -name {k} {v}' for k, v in (('TOP_LEVEL_ENTITY', 'apf_top'), ('PROJECT_OUTPUT_DIRECTORY', 'output_files'), ('NUM_PARALLEL_PROCESSORS', 'ALL'), ('SEED', seed), ('SDC_FILE', 'pocket.sdc'), ('MIF_FILE', 'apf/build_id.mif'))]
    qsf += [f'set_global_assignment -name {"SYSTEMVERILOG_FILE" if f.suffix == ".sv" else "VERILOG_FILE"} "{f}" -library work' for f in files]
    (d / 'apf_top.qsf').write_text('\n'.join(qsf) + '\n'); (d / 'apf_top.qpf').write_text('PROJECT_REVISION = "apf_top"\n')
    (d / 'pocket.sdc').write_text(f'source "{APF / "apf_constraints.sdc"}"\nderive_pll_clocks\nderive_clock_uncertainty\n' + SDC)
    m = dict(version=VERSION, seed=seed, sources={str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files + hexes})
    (d / 'manifest.json').write_text(json.dumps(m, indent=2) + '\n')


def fit(d, seed, mode):
    d = Path(d).resolve(); prepare(d, seed); rc = 0
    for tool in ['quartus_map'] if mode == 'map' else ['quartus_map', 'quartus_fit', 'quartus_sta', 'quartus_asm']:
        with (d / f'{tool}.log').open('w') as log: rc = subprocess.run([tool, 'apf_top'], cwd=d, stdout=log, stderr=subprocess.STDOUT).returncode
        if rc: break
    if rc: line = f'FAILED at {tool} (rc {rc})'; print('\n'.join(l for l in (d / f'{tool}.log').read_text().splitlines() if l.startswith('Error'))[:4000])
    elif mode == 'map': line = 'map-only OK'
    else:
        labs = re.search(r'Total LABs:[^\n]*?([\d,]+) / ', (d / 'output_files/apf_top.fit.rpt').read_text(errors='replace'))
        worst = min((float(s) for s in re.findall(r'Slack\s*:\s*(-?[\d.]+)', (d / 'output_files/apf_top.sta.summary').read_text())), default=None)
        line = f"fit {labs[1] if labs else '?'} LABs, worst slack {worst} ns, rbf {'yes' if (d / 'output_files/apf_top.rbf').is_file() else 'no'}"
    for f in ('map', 'sta'):
        p = d / f'{"quartus_" + f}.log'
        if p.is_file(): print('\n'.join(l.strip() for l in p.read_text(errors='replace').splitlines() if re.match(r'\s*(Critical Warning|Warning \((10|12|13|276|332))', l))[:4000])
    line = f'RESULT cheatmanager s{seed}: {mode} {line}'; (d / 'result.txt').write_text(line + '\n'); print(line); return rc


def never_written(folder=RTL):
    """registers and nets that are read but that nothing drives. A start value hides one from Quartus and from Verilator, so it is taken out first."""
    verilator = os.environ.get('VERILATOR') or shutil.which('verilator')
    if not verilator: raise SystemExit('verilator is needed (or set VERILATOR)')
    with tempfile.TemporaryDirectory() as d:
        for p in Path(folder).glob('*.*'):
            t = p.read_text()
            if p.suffix == '.sv': t = re.sub(r'\breg\b[^;()]*;', lambda m: re.sub(r'\s*=\s*[^,;]+', '', m[0]), t)
            (Path(d) / p.name).write_text(t)
        (Path(d) / 'dt.v').write_text(DATATABLE)
        r = subprocess.run([verilator, '--lint-only', '-Wall', '-Wno-fatal', '--top-module', 'cheat_shell', *map(str, verilog(Path(d))), str(APF / 'common.v'), 'dt.v'], cwd=d, capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stderr[-3000:])
    return [l for l in r.stderr.splitlines() if re.match(r'%Warning-(UNDRIVEN|IMPLICIT)', l) and re.search(r': (\S*/)?cheat_\w+\.sv:', l)]


# what the bench and the lint have in place of Altera's RAM
DATATABLE = ('module mf_datatable(input [9:0] address_a, address_b, input clock_a, clock_b, input [31:0] data_a, data_b, input wren_a, wren_b, output reg [31:0] q_a, q_b); reg [31:0] m[0:1023]; '
             'always @(posedge clock_a) begin q_a<=m[address_a]; if (wren_b) m[address_b]<=data_b; q_b<=m[address_b]; end endmodule\n')


def hardware_sums():
    """a line for each file of the hardware (the program is in the hex files) and of its check; check_core.py writes them to checked.sha256 when all is well"""
    files = verilog() + sorted(RTL.glob('*.hex')) + [APF / 'common.v', ROOT / 'sim/tb_cheat_shell.cpp', ROOT / 'scripts/check_core.py', ROOT / 'scripts/check_program.py']
    return 'PASS\n' + ''.join(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(ROOT)}\n' for f in files)


def checked():
    f = ROOT / 'checked.sha256'
    if not f.is_file(): raise SystemExit('the hardware check has not passed: run scripts/check_core.py first')
    old, new = f.read_text().splitlines(), hardware_sums().splitlines()
    if old != new: raise SystemExit('the hardware check passed for other files, run scripts/check_core.py again: ' + ', '.join(l.split()[-1] for l in new if l not in old))
    same_limits()
    if never_written(): raise SystemExit('\n'.join(never_written()))


PLATFORMS = ['cheatmanager', 'cheats']      # its own first: other cores name `cheats` too, to read the file, and must not stand in this core's place in the menu. It can open files in these folders only


REPO = 'https://github.com/GuardianSoul/openfpga-CheatManager'


def package(project, out):
    import art      # needs Pillow, which a machine that only fits may not have
    checked()
    fitted = json.loads((Path(project) / 'manifest.json').read_text())['sources']; now = {f'rtl/{p.name}': hashlib.sha256(p.read_bytes()).hexdigest() for p in RTL.glob('*.*')}
    if any(fitted.get(k) != v for k, v in now.items()): raise SystemExit('this fit is of other hardware files: ' + ', '.join(k for k, v in now.items() if fitted.get(k) != v))
    project, out = Path(project).resolve(), Path(out).resolve(); rbf = project / 'output_files/apf_top.rbf'
    if not rbf.is_file(): raise SystemExit('no RBF in ' + str(project))
    if out.exists(): raise SystemExit(f'{out} exists')
    sd = out / 'SD'; core = sd / 'Cores/GuardianSoul.CheatManager'; core.mkdir(parents=True)
    (core / 'bitstream.rbf_r').write_bytes(rbf.read_bytes().translate(bytes(int(f'{b:08b}'[::-1], 2) for b in range(256))))
    (core / 'icon.bin').write_bytes(art.bin(art.picture('icon')))      # updaters fail on a core without one
    def write(name, value): (core / name).write_text(json.dumps(value, indent=2) + '\n')
    write('core.json', {'core': {'magic': 'APF_VER_1', 'metadata': {'platform_ids': PLATFORMS, 'shortname': 'CheatManager', 'description': 'Manage your cheats on the Pocket, for supported cores', 'author': 'GuardianSoul',
          'url': REPO, 'version': VERSION, 'date_release': DATE},
          'framework': {'target_product': 'Analogue Pocket', 'version_required': '1.1', 'sleep_supported': False, 'dock': {'supported': True, 'analog_output': False}, 'hardware': {'link_port': False, 'cartridge_adapter': -1}},
          'cores': [{'name': 'default', 'id': 0, 'filename': 'bitstream.rbf_r'}]}})
    write('updaters.json', {'plugins': [REPO + '-plugin'], 'declare_ai': ['Claude']})      # Pocket Sync and pupdate suggest the plugin with the core, and say what the core was written with
    write('data.json', {'data': {'magic': 'APF_VER_1', 'data_slots': [                      # 0x001 user picks it, 0x008 read-only; not required: the Pocket would ask for it before the platforms. 0x1000000: in the second platform's folder. No .txt: the file list would offer the how-to. The order: cheat_shell.sv
        {'name': 'Cheat File', 'id': 10, 'required': False, 'parameters': '0x1000009', 'deferload': True, 'extensions': ['cht'], 'address': '0x20000000'},
        {'name': 'Cheat file', 'id': 1, 'required': False, 'parameters': '0x1000000', 'deferload': True, 'extensions': ['bin'], 'address': '0x20000000'}]}})
    write('video.json', {'video': {'magic': 'APF_VER_1', 'scaler_modes': [{'width': 800, 'height': 720, 'aspect_w': 10, 'aspect_h': 9, 'rotation': 0, 'mirror': 0}]}})
    write('input.json', {'input': {'magic': 'APF_VER_1', 'controllers': []}}); write('variants.json', {'variants': {'magic': 'APF_VER_1', 'variant_list': []}})
    write('interact.json', {'interact': {'magic': 'APF_VER_1', 'variables': [], 'messages': []}}); write('audio.json', {'audio': {'magic': 'APF_VER_1'}})
    shutil.copy(ROOT / 'support/info.txt', core)
    lic = core / 'licenses'; lic.mkdir(); shutil.copy(ROOT / 'THIRD_PARTY_NOTICES.md', lic); shutil.copy(SERV / 'LICENSE', lic / 'SERV-ISC.txt')
    shutil.copy(APF / 'APF-NOTICE.txt', lic); shutil.copy(ROOT / 'LICENSE', lic / 'MIT.txt')
    (sd / 'Platforms/_images').mkdir(parents=True); p = PLATFORMS[0]      # only its own: openFPGA Library makes a card for every platform that comes with a .json, and `cheats` is just the shared folder (as `analogizer` and `jtpatreon`, which come without one)
    (sd / f'Platforms/_images/{p}.bin').write_bytes(art.bin(art.picture('banner')))
    (sd / f'Platforms/{p}.json').write_text(json.dumps({'platform': {'category': 'Utility', 'name': 'Cheat Manager', 'year': 2026, 'manufacturer': 'GuardianSoul'}}, indent=2) + '\n')
    d = sd / 'Assets/cheats/common'; d.mkdir(parents=True)
    for n in ('HOW-TO-ADD-CHEATS.txt', 'How to add cheats.cht'): shutil.copy(ROOT / 'support' / n, d)      # to read on a computer; to pick on a Pocket without lists
    # No folders of consoles: a core that reads cheats brings its own, with its console file if it has one
    try: PRIVATE = re.compile(__import__('export_repos').LEAK.pattern.decode(), re.I)      # not in the public repository
    except ImportError: PRIVATE = re.compile('(?!)')
    for p in sorted(sd.rglob('*')):
        if p.is_file() and p.suffix not in ('.rbf_r', '.bin') and PRIVATE.search(p.read_text()): raise SystemExit(f'{p.relative_to(sd)} names a private place: {PRIVATE.search(p.read_text())[0]}')
    z = out / f'GuardianSoul.CheatManager_{VERSION}_{DATE}.zip'      # Analogue's recommended form
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
        for p in sorted(sd.rglob('*')):
            if p.is_file(): f.write(p, p.relative_to(sd))
    return z


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest='cmd', required=True)
    w = sub.add_parser('firmware'); w.add_argument('--check', action='store_true'); p = sub.add_parser('prepare'); p.add_argument('dir'); p.add_argument('--seed', type=int, default=1)
    f = sub.add_parser('fit'); f.add_argument('dir'); f.add_argument('seed', type=int); f.add_argument('mode', choices=('fit', 'map')); k = sub.add_parser('package'); k.add_argument('project'); k.add_argument('out')
    a = ap.parse_args()
    if a.cmd == 'firmware': print(f'{firmware(a.check)} of {1 << 18} bytes used')
    elif a.cmd == 'prepare': prepare(a.dir, a.seed)
    elif a.cmd == 'fit': raise SystemExit(fit(a.dir, a.seed, a.mode))
    else: print(package(a.project, a.out))


if __name__ == '__main__': main()
