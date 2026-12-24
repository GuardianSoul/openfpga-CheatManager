# Building

## Tools

- Quartus Prime 25.1 with Cyclone V device support, for the bitstream
- Python 3.10 or newer, with Pillow for the pictures and the package
- For the program: clang with riscv32, lld and llvm-objcopy
- For the checks: a C compiler and Verilator

## Rebuild a release

Every release comes with `GuardianSoul.CheatManager_<version>_<date>_source.tar.gz`: the exact Quartus project its bitstream was built from. Open `apf_top.qpf` in Quartus and compile.
The fitter seed is already set.

## Commands

| Command | What it does |
|---|---|
| `scripts/font.py` | The letters, `fw/font.h` (Python with Pillow) |
| `scripts/art.py` | The banner and the icon, `art/` (Python with Pillow) |
| `scripts/build.py firmware` | Program to `rtl/cheat_fw*.hex` (clang with riscv32, lld, llvm-objcopy) |
| `scripts/build.py fit DIR 1 fit` | Quartus project and bitstream |
| `scripts/build.py package DIR OUT` | Files for the SD card |
| `scripts/check_program.py` | The program on a PC with a made-up SD card, seven kinds of console, faults planted in it |
| `scripts/pictures.py DIR` | Every page as a picture, step by step |
| `scripts/check_core.py` | The hardware with the real program and a Pocket's side of the bridge, every frame's signals, 24 planted faults (Verilator); `build.py package` needs its pass for these very files, and `build.py firmware` stops on a register that is read but never written |

The order for a new package: `firmware`, `check_core.py`, `fit`, `package`.

The plugin has a repository of its own: [openfpga-CheatManager-plugin](https://github.com/GuardianSoul/openfpga-CheatManager-plugin).
