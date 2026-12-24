# Third-party notices

Cheat Manager's own files are [MIT](LICENSE). These parts are by others and keep their own terms. The folders are in `third_party/`.

| Part | From | License |
|---|---|---|
| `serv/`: SERV RISC-V CPU, unchanged | [olofk/serv](https://github.com/olofk/serv) `f200eb2`, copyright Olof Kindgren | ISC (`third_party/serv/LICENSE`) |
| `apf/`: Analogue Pocket Framework: `apf_top.v` (JTAG pins removed), `common.v`, `io_bridge_peripheral.v`, `io_pad_controller.v`, `core_bridge_cmd.v`, `apf_constraints.sdc` | Analogue Enterprises Limited | APF Software License Agreement and [Pocket EULA](https://www.analogue.link/pocket-eula), in the files |
| `apf/mf_*.v`: DDR pins, a small RAM and the audio PLL, made by Quartus | Intel Corporation | Intel's terms, in the files |
| `apf/sound_i2s.sv` | Adam Gastineau (agg23) | MIT (in the file) |
| `apf/pocket_pins.tcl`: board settings | OpenGateware authors and contributors | CC0-1.0 |
| Letters in the banner, `art/banner.png` | [URW Gothic Demi](https://github.com/ArtifexSoftware/urw-base35-fonts), copyright URW++ Design & Development | A picture of the letters; the font itself is not included |
| Port list of `rtl/core_top.sv` | [agg23/openfpga-litex](https://github.com/agg23/openfpga-litex) | MIT (`third_party/apf/APF-NOTICE.txt`) |

The files in `apf/` are the same as in [agg23/openfpga-litex](https://github.com/agg23/openfpga-litex) `c21570d`, apart from the JTAG pins and `pocket_pins.tcl`, which is a part of its `pocket.tcl`.
