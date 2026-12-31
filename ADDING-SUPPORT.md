# Add cheats to your core

Your core opens one file and runs the cheats in it that are on. That is all you build.

Players get the files with the plugin [Update Cheat Files](https://github.com/GuardianSoul/openfpga-CheatManager-plugin) and switch cheats on or off in [Cheat Manager](README.md).
You need no cheat menu and no cheat database, and nobody has to approve your core.

**Cheat Manager can only read and change files in `Assets/cheats`.** The Pocket gives a core no access to the folders of other platforms, so your core has to use the cheat file in that folder.

There are two kinds of file. Choose one:

| | Text file | Binary file |
|---|---|---|
| What it is | The game's own `.cht`, with all its cheats | One small file for your console, with only the codes that are on |
| Your core | Reads text, so it needs a processor or a text reader | Reads numbers from a table |
| You also make | Nothing | A short text file that describes your console's codes |
| Good for | Most cores with a processor | Cores without one, or with little room |
| Used by | [GB Plus and GBC Plus](https://github.com/florianalber/gbc-plus) (from 1.2.0) | [PlayStation](https://github.com/GuardianSoul/openfpga-PlayStation) (from 0.6.5), [Nintendo DS](https://github.com/GuardianSoul/openfpga-NintendoDS) (from 0.6.0), [NES](https://github.com/GrouchoGlasses42/openfpga-NES) by GrouchoGlasses42 (from 1.3.0) |

Players notice no difference. The steps below are for the text file. For the binary file, read [console files](docs/console-files.md) and [the cheat file](docs/cheat-file.md); steps 1, 5 and 6 are the same.

## 1. Add `cheats` to core.json

Put it after your own platform:

    "platform_ids": ["gbc", "cheats"]

Your core can now open files in `Assets/cheats`, and the plugin knows that your core supports cheats.

Don't add a `Platforms/cheats.json` or an image for it. openFPGA Library would show "Cheats" as a console of its own.

## 2. Open the game's cheat file

The cheat file has the same name as the game file, but ends in `.cht`:

| The player starts | Your core opens |
|---|---|
| `Assets/gbc/common/Zelda (USA).gbc` | `Assets/cheats/common/gbc/Zelda (USA).cht` |

To do this in your core:

1. Get the name of the game file with command `0x0190`.
2. Remove the folder and the extension. Put `Assets/cheats/common/gbc/` in front and `.cht` behind it, with your own platform instead of `gbc`.
3. Open that file with command `0x0192`, on a data slot of its own (below).
4. Opening does not load the file yet. Load it with command `0x0180`; length `0xFFFFFFFF` is the whole file.

If the file isn't there, the game has no cheats. Just start the game.

The data slot goes in data.json, with an `id` and `address` that are free in your core. With `deferload` the Pocket leaves the slot alone until your core asks for it:

    {
      "name": "Cheat Manager",
      "id": 22,
      "required": false,
      "parameters": "0x0",
      "deferload": true,
      "extensions": ["cht"],
      "address": "0x70000000"
    }

The commands are in [Analogue's documentation](https://www.analogue.co/developer/docs/host-target-commands).

**Easier to build:** let the player pick the file. Add this to data.json, with an `id` and `address` that are free in your core:

    {
      "name": "Cheat File",
      "id": 10,
      "required": false,
      "parameters": "0x1000009",
      "extensions": ["cht"],
      "address": "0x20000000"
    }

## 3. Read the file

Each cheat has a name, a code, and whether it is on:

    cheat0_desc = "Infinite Lives"
    cheat0_code = "010CAAC6+010DAAC6"
    cheat0_enable = true

- A cheat is on when `enable` is `true` or `1`. Anything else is off, also when a cheat has no `enable` line.
- A `+` separates the codes of one cheat. Run all of them.
- There can be any number of spaces around the `=`.
- Skip all other lines.

You can use this C function, which does all of that. It is free to use ([MIT](LICENSE)):

```c
#include <string.h>

/* Calls run() with the codes of every cheat that is on, such as 010CAAC6+010DAAC6. */
void cheats_on(const char *p, const char *end, void (*run)(const char *codes, int length))
{
    const char *code = 0; int length = 0, on = 0, last = -1;
    while (p < end) {
        const char *line = p, *eol = memchr(p, '\n', end - p);
        if (!eol) eol = end;
        p = eol < end ? eol + 1 : end;
        while (line < eol && (*line == ' ' || *line == '\t')) line++;
        if (eol - line < 6 || memcmp(line, "cheat", 5)) continue;
        int n = 0; const char *key = line + 5;
        while (key < eol && *key >= '0' && *key <= '9') n = n * 10 + (*key++ - '0');
        if (key == line + 5) continue;                         /* "cheats = 12" */
        const char *v = memchr(key, '=', eol - key);
        if (!v) continue;
        do v++; while (v < eol && (*v == ' ' || *v == '\t' || *v == '"'));
        const char *w = v;
        while (w < eol && *w != '"' && *w != '\r' && *w != ' ' && *w != '\t') w++;
        if (n != last) { code = 0; on = 0; last = n; }         /* the lines of one cheat stand together */
        if (eol - key > 5 && !memcmp(key, "_code", 5)) {
            while (w < eol && *w != '"' && *w != '\r') w++;    /* a code can have spaces in it */
            code = v; length = w - v;
        } else if (eol - key > 7 && !memcmp(key, "_enable", 7))
            on = (w - v == 4 && !memcmp(v, "true", 4)) || (w - v == 1 && *v == '1');
        if (code && on) { run(code, length); code = 0; }
    }
}
```

## 4. Run the codes

How a code works depends on the console. These are the codes in the lists from the plugin:

| Console | Codes |
|---|---|
| Game Boy, Game Boy Color | GameShark `010CAAC6`, Game Genie `058-BA8` or `058-BA8-E66` |
| Master System, Game Gear, SG-1000 | Action Replay `00C1-1C02`, Game Genie `058-BA8` or `058-BA8-E66` |
| Game Boy Advance | CodeBreaker, 12 digits without a space |
| PC Engine, Atari 5200 and 7800, ColecoVision, Jaguar, Lynx, WonderSwan Color | Address and value, `1F03D8:2F` |
| Other consoles | See [libretro's lists](https://github.com/libretro/libretro-database/tree/master/cht) |

The file has all cheats of the game, and most are off. If your core has room for a limited number of codes, count only the cheats that are on.

Skip codes that your core doesn't know. Tell players which kinds of codes work, and how many can be on.

## 5. Test it

Make a cheat file for a game you have, with one cheat that is off. Switch it on in Cheat Manager and start the game.

If the game isn't in Cheat Manager, press the Analogue button, choose Core Settings, then Load Cheat File, and pick your file once.

Before you release, check that:

- [ ] The game runs as usual without a cheat file, with an empty one, and with all cheats off.
- [ ] A cheat works when it is on, and stops working after you switch it off and start the game again.
- [ ] A cheat at the end of a long file works when it is the only one that is on.
- [ ] The game still runs when more cheats are on than your core can hold.
- [ ] Sleep and save states still work with a cheat on, if your core has them.

## 6. Tell your players

You can copy this to your README:

> **Cheats:** install [Cheat Manager](https://github.com/GuardianSoul/openfpga-CheatManager) and run the plugin [Update Cheat Files](https://github.com/GuardianSoul/openfpga-CheatManager-plugin) in Pocket Sync or pupdate.
> Then switch cheats on in Cheat Manager and start the game.

## Questions

**What if a player has several versions of a game?**
Each file name has its own cheat file. Files with the same name in different folders share one.

**What if my core already reads a `.cht` next to the game?**
You can keep that, but look in `Assets/cheats` first. Cheat Manager can't read or change a file next to the game, so if that one goes first, its switches do nothing.
When your core has `cheats` in core.json, the plugin moves those files to `Assets/cheats` the next time it runs.

**What about games with several discs?**
With an `.m3u` file, all discs use the cheat file with the name of the `.m3u`. Read it once at the start and keep it when the disc is changed. Without an `.m3u`, each disc has its own cheat file.

**How does the plugin find the games?**
It looks for files with the `extensions` of the first slot in your data.json. Put the game there.

**What if the plugin has no cheats for my console?**
Players can put their own `.cht` files in the folder. Cheat Manager shows those too.

**Can a cheat damage a save?**
Yes, if it was made for another version of the game. The plugin only adds cheats for the version in the game's file name.

**Something else?**
[Open an issue](https://github.com/GuardianSoul/openfpga-CheatManager/issues).
