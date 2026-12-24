# Console files

Only for a core that reads a [cheat file](cheat-file.md) of its own instead of the lists. [Cores that read the lists](../ADDING-SUPPORT.md) need none: a console without this file has its switches in the lists.

A text file `<platform>.system` in `Assets/cheats/common`, one `name = value` a line; lines with `#` or `;` in front are remarks. At most
4 KB. Lists in the folder `Assets/cheats/common/<platform>`, or in folders inside it, belong to this console. Example: [playstation.system](../consoles/playstation.system).

This file is what makes the Cheat Manager show a platform: a core that can use cheats puts it there with its own package, and needs nobody's approval. A folder with
lists but without this file isn't shown, because no core would use them. The Pocket's own file browser (Load Cheat File) shows every folder.

| Name | Value |
|---|---|
| `name` | What the manager shows, up to 23 characters. The folder has the file's name, not this one |
| `tag` | 1 to 4 characters, the console's short name. It stands at the left of its name in the list of platforms, and in the cheat file, so a core can see that the file is for it |
| `file` | The cheat file's name in `Assets/cheats/common`: letters, digits, `-`, `_`, `.`, ending in `.bin` |
| `id` | How the core tells games apart, see below |
| `start` | Optional. What the page for entering a game's code begins with, such as the most common letters (`SLUS_000.00`). It must fit `id` |
| `hint` | Optional. A line on that page, up to 47 characters: how the code printed on the game is entered |
| `code` | What a code looks like, see below |
| `types` | Optional. The first two hex digits of the codes the core can run, separated by spaces, with ranges (`D0-D3`). Without it, all |
| `max` | Optional. How many codes one game can have, 64 without it, 1000 at most |
| `end` | Optional. Two 8-digit hex numbers that must close every cheat; the manager adds them where they are missing |

Other names are skipped; some are for the plugin [Update Cheat Files](https://github.com/GuardianSoul/openfpga-CheatManager-plugin/blob/main/docs/plugin.md). A console file with a mistake is refused; the manager then says so and writes nothing.

## `id`

| Value | The game's id in the cheat file |
|---|---|
| a pattern, such as `AAAA_999.99` | The game's own code: `A` is a letter, `9` a digit, `X` either, anything else stands for itself. Up to 15 characters. It is taken from a `[SLUS_005.94]` line in the list or from the list's file name (`SLUS-00594` and `SLUS00594` count too); otherwise the user enters it. If the pattern has no `9`, it must stand in `[ ]`, since four letters could be any word. An end in brackets is optional: `XXXX(.9)` takes `ADME` and `ADME.1`, for a console whose revisions share a code; the core then looks for the longer id first |
| `filename` | The CRC-32 (as in zip files) of the list's file name, without folder and extension, in lower case, as 8 hex digits. A core can do the same with its game's file name, which the Pocket gives it. Libretro's lists are named after the game files, so they match as they are |
| `none` | No id: the file has the cheats of one game, the last one saved. The simplest for a core; the user has to change it for every game |

## `code`

| Value | Codes | In the cheat file |
|---|---|---|
| `8+4` | 8 hex digits, then 4: `80012345 0063` | Two numbers |
| `8` | 8 hex digits, also `7E0D-BE09` | A number and 0 |
| `6+2`, `8+1`, `8+8`, … | 1 to 8 digits, then 0 to 8 | Two numbers |
| `text` | Up to 8 letters and digits, such as Game Genie's `SXIOPO` or `ABCD-EFGH` (a `-` is left out) | The characters, rest 0 |

With `text`, a plain text list must mark its names (`#name`, `[name]` or `"name"`), because a name could be a code. A `.cht` file always works.
