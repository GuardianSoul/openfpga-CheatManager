# Cheat Manager for the Analogue Pocket

<p align="center">
  <img src="art/banner.png" alt="Cheat Manager">
</p>

Manage your cheats directly on the Analogue Pocket, for supported cores.

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/guardiansoul7)

> **It only works with game cores that support Cheat Manager.** In any other core the cheats do nothing.

Supported cores:

- [PlayStation](https://github.com/GuardianSoul/openfpga-PlayStation), from version 0.6.5
- [Nintendo DS](https://github.com/GuardianSoul/openfpga-NintendoDS), from version 0.6.0
- [GB Plus and GBC Plus](https://github.com/florianalber/gbc-plus) by florianalber, from version 1.2.0
- [NES](https://github.com/GrouchoGlasses42/openfpga-NES) by GrouchoGlasses42, from version 1.3.0
- **[Add your core](ADDING-SUPPORT.md)**: a guide for developers, step by step, with sample code

## Install

1. Install a core that supports Cheat Manager.
2. Unzip the Cheat Manager download and copy the folders `Assets`, `Cores` and `Platforms` to your SD card.
3. Get cheats for your games. The easy way is the plugin [Update Cheat Files](https://github.com/GuardianSoul/openfpga-CheatManager-plugin) in Pocket Sync or pupdate: it looks at the games on your SD card and downloads their cheats.
   You can also [add them yourself](support/HOW-TO-ADD-CHEATS.txt).

## Use

1. On the Pocket, open **openFPGA**, **Utility**, **Cheat Manager**.
2. Choose the platform and the game.
3. Press the A button to turn a cheat on or off. It is saved automatically.
4. Start the game in its own core.

- A filled circle means that a cheat is on, or that a game has cheats on. In the list of games, the X button turns all cheats of a game off.
- In a game's list, the Y button searches the cheats by name. The X button opens the options: sort the cheats, show only those that are on, or turn all of them off or on.
- **Is a game missing?** Press the Analogue button, open Core Settings and choose **Load Cheat File**.
- **Is a cheat grey?** Then it can't be turned on. Select it to see why.
- **Is a cheat on, but nothing happens?** The game's core may not support that kind of cheat, or the cheat is for another version of the game.
- Save on another slot before you try a cheat. Some cheats can damage a save.

## Building from source

See [BUILDING.md](BUILDING.md) and [How it works](docs/how-it-works.md).

## How this was made

Cheat Manager and its plugin were written with AI coding assistants (Anthropic Claude): the hardware, the program, the plugin, the tests and the documentation. A human
maintainer directed the work, made the design decisions and tried it on a Pocket. The parts under Credits were written by their own authors. The changes are checked by the tests
in [BUILDING.md](BUILDING.md); even so, review it with that origin in mind.

## Credits

- [SERV](https://github.com/olofk/serv) by Olof Kindgren: the small RISC-V CPU that runs the program.
- [URW Gothic](https://github.com/ArtifexSoftware/urw-base35-fonts) by URW++: the banner's letters.
- Adam Gastineau ([agg23](https://github.com/agg23)): the audio output and the port list of the core.
- Analogue: the Pocket framework files. OpenGateware: the board settings.
- The [libretro](https://github.com/libretro/libretro-database) project and its contributors: the cheat lists that the plugin finds.

Versions and licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) for the files made for this project. Third-party parts keep their own terms: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Not affiliated with Analogue or with the makers of the consoles and games. Their names are trademarks of their owners.
