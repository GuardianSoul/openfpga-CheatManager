# The cheat file

`Assets/cheats/common/<file>.bin`, one for each console. The manager writes it; a core only reads it, and needs no text parser and no
menu for cheats. All numbers are 32 bits, little endian; offsets count bytes from the start of the file and are multiples of 4.

| Header (32 bytes) | |
|---|---|
| 0x00 | `CHT1` |
| 0x04 | The console file's `tag`, rest 0 |
| 0x08 | Offset of the game table (32) |
| 0x0C | Number of games |
| 0x10 | Length of the file in bytes |
| 0x14 | 0, 0, 0 |

| Game (32 bytes) | |
|---|---|
| 0x00 | Game id as text, rest 0 (all 0 with `id = none`) |
| 0x0C | With an id of at most 11 letters (`id` is a pattern): the name check, below, or 0. Longer ids and other kinds use all 16 bytes and have no check |
| 0x10 | Offset of its codes |
| 0x14 | Number of codes |
| 0x18 | Sum of all 32-bit words of its codes |
| 0x1C | Offset of its name for people, 32 bytes, rest 0; 0 if it has none. A core can ignore it. Between it and the codes the manager keeps the path of the game's list, to open it again |

A code is two 32-bit words. Only codes that are switched on are in the file, at most `max` for a game.

## Rules for a core

- **Keep the order.** A code can depend on the one before it.
- **Check the sum** and the tag. If the header isn't `CHT1` (also all zeros: a save that was cut off) or a sum is wrong, use no cheats.
- Go by the offsets. Take the first game that fits: the manager puts games with a name check before those without.
- No file means no cheats. That is not an error.

## The name check

Two versions of a game can have the same code on the disc: an original and its Rev 1, whose cheats differ. A list can therefore say which
file it is for, in a remark anywhere in it (the last one counts):

    ; game = Spyro - Year of the Dragon (USA) (Rev 1)

That is the **name of the file the game is started with**: the playlist (`.m3u`) if there is one, otherwise the cue or image.

- Without its folder and without its extension: what stands after the last `/` and before the last `.`.
- Byte for byte as it is on the SD card, in UTF-8. Capitals, spaces, brackets and accents all count; nothing is changed.
- Spaces around the name in the remark don't count. A list is read as it is, so it must be UTF-8 if the name has accents.

The check is a 32-bit sum of those bytes: start with 0, then for each byte `sum = sum * 33 + byte`. [name-check.tsv](name-check.tsv) has
examples; the manager's, the plugin's and the PSX core's tests all use them.

What a core does with it:

| Bytes 12-15 | The game's cheats are for |
|---|---|
| 0 | any file whose disc has this code |
| anything else | only the started file with this sum. The code is not compared, so the other discs of the game keep their cheats after a restart |

- Take the name when the game is started and keep it when discs are swapped.
- No name from the Pocket: use only games without a check.
- A core that doesn't support this leaves out games whose bytes 12-15 aren't 0, by comparing all 16 bytes of the id.

If the game's file gets another name, the list no longer fits and its cheats stay off. Correct the remark, then open the list once in the Cheat
Manager: the choices go along to the new name and are saved by themselves. Remove the remark and the list is for any file with that code.

## How a core gets the file

- **By path:** add `cheats` to `platform_ids` in core.json, after the core's own platform and never first (four platforms at most), and open the file with the Pocket's command 0x0192
  into a data slot that is not core-specific.
- **As a data slot:** with `cheats` as, say, the second platform, a slot with `filename` set and `parameters` 0x01000000 (platform 1) is
  loaded at start like any other file, with no command at all. With `id = none` the codes are then at a fixed place: the first game's
  table entry is at 0x20.

Both follow Analogue's documentation; neither has been tried on a Pocket with this file yet.

## Size

The manager keeps files up to 24 KB: some 400 games with a few codes each.
