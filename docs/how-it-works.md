# How it works

- **Hardware** (`rtl/`): a SERV RISC-V CPU at 74.25 MHz, four bits a step, with 256 KB block RAM that the Pocket can reach too, 16 KB more for the CPU alone (stack, search), the Pocket's file commands, the buttons and a
  picture of 267 × 240 points (800 × 720, three pixels a point). The hardware draws the white pill, grey text, the switches and the scroll bar, and it keeps every button that is pressed until the program has seen it. `cheat_shell.sv` is everything but the pins and clocks, so the bench tests the wiring of the real core.
- **Program** (`fw/cheats.c`): one file without a library. `cheat_hw.h` is the hardware, `cheat_hw_host.h` the same for a PC.
- **Look** (`fw/screen.h`): the Pocket's own menu, measured from a photo: black, its letters at its size, the chosen line in a white pill. The platforms start a quarter in
  as in that menu; the other pages use the full width, because cheats have long names. The games and the cheats have the size of the Pocket's file browser: 14 points a line. The Pocket's own switch (white inside for on, black inside for off; counted from a photo) stands on the right, a circle of 10 × 10 points, as large as those of the letters. A list that moves draws one new line where nobody sees it, and the hardware then shows the lines in their new order from one picture to the next. A list that is longer than its page has the Pocket's scroll bar. A message about something that went wrong stands on red, the way to add a game on blue. A chosen name too long for its line moves; others end in `...`.
  `scripts/font.py` makes the letters, small and large, drawn for this core.
- **Files:** slot 10 is the cheat list. The Pocket opens its file browser for it from Core Settings (Load Cheat File), not at the start;
  a core can't list files or open that browser itself. Analogue's documentation doesn't say whether people can leave the Cheats folder in that browser (read 2026-12-24), and it was not tried. The program
  looks at the path of what was picked: outside the folder it says so and changes nothing. Sizes come from the Pocket's slot table, which follows every pick and open; its order is
  that of `data.json`, and `cheat_shell.sv` counts on it. The list's folder names the console. Into slot 1 the program opens the other files by path.
- **Where a switch is saved:** in the list itself, on the cheat's `cheatN_enable` line, unless the console has a [console file](console-files.md); then in that core's cheat file. In a list the `=` and the value give way
  to as many characters: `= false` and `=  true`, `= true` and `=false`. So the file never grows or moves, and wherever a write stops the rest of the list is as it was. The program first reads the place; is
  the `=` not there, the list was changed meanwhile and nothing is written. After each write it reads the switch back, and the page shows what is in the file, also when the save failed.
  A write that stops halfway can leave a mixture such as `= tralse`. Only `true` and `1` are on, so that is off; the next save writes it whole, and the plugin makes it `false`.
  A cheat without that line can't be switched; the plugin adds the lines.
- **The first pages:** the consoles that have a list, then the games of one. A core can't see which files are on the card, so both come from `Assets/cheats/common/games.txt`:
  a path a line, written by the [plugin](https://github.com/GuardianSoul/openfpga-CheatManager-plugin/blob/main/docs/plugin.md#what-it-writes), then `|`, `*` for a list with cheats on or `-`, and the console's tag. A line such as `gbc/|Game Boy Color` says what to call a folder; for a console file that is its `name`. The mark is only for this page; the program corrects it when it opens or changes a list. A list picked in the Pocket's browser is added to it; one that is gone and has no cheats on is taken out. A game
  that has cheats on is shown even if the file doesn't have it. The program tries to open the cheat file of each
  game that has cheats on: is it no longer on the card, its cheats go off. That is when the Cheat Manager runs; a core only reads what was saved. Without any, the page says how to get lists.
- **Copies of a game:** files with one game code share one list. With more than one on the card (`copies.txt`, from the plugin) opening the game shows **All copies** and each file by its name. The page
  of a copy shows what that copy uses. The page of All copies shows what every copy has on; turning a cheat on or off there does that for each copy, and leaves its other cheats alone.
  In the core's file, copies that all have the same cheats on are one game without a name check. Once they differ, each copy with cheats on is a game of its own with the
  [check](cheat-file.md#the-name-check) of its file name, and one without has none. So a core finds at most one that fits. A game with several discs always gets the checks, because each disc has another code.
  If only one file is left, the list opens at once and the choices for a copy that is gone go away.
- **What the Pocket does with a file opened by path** (0.1.0 could not save because of the first one):
  - only files below Assets or Saves of the core's own platforms (`platform_ids` in core.json, four at most) can be opened or made; anything else is error 4, "malformed path" (a Pocket, 2026-12-23). The checks' card refuses them too;
  - the path is bytes, but the flags and the size are numbers, high byte first on the bridge;
  - it makes a missing file only with both flags, create and resize, and says "created" also when the folder is missing and nothing was made,
    so the program compares the size in the table;
  - after each open it tells the core of a new file in that slot, as it does after a pick;
  - a read across the file's end succeeds and gives a part, a write past the end lands at the end. The program does neither.

  Most of this was measured by [picocomputer/rp6502](https://github.com/picocomputer/rp6502) (`src/host/pocket/README.md`); the checks' made-up card
  does the same. None of its code is used.
- **The cheats of a game:** fourteen at a time. The game's code is at the bottom right, or behind the title when it is too long for that; "Saving..." and "Saved." stand there for a moment. A longer message takes the last two lines' place.
- **Search and options:** Y shows a keyboard under the first six cheats. What is typed can stand anywhere in a name; capitals make no difference. Every letter is seen at once, and the cheats follow when no other
  press waits. After a letter only the cheats that are left are looked at, after Delete all of them again. X has the order (as in the list, or A to Z; it stays until the Cheat Manager is closed; a long list says `Sorting...` meanwhile), only the cheats that are on, and all off or on; with an order or
  a choice of the user's, `Options` is yellow, and so is `Search` when the cheats are those that were searched for. When not all cheats are shown, the title has how many there are, and B goes back to all of them first. A cheat turned off while only those that are on are shown stays until the page is made again.
- **Saving:** by itself, three quarters of a second after the last switch, when the page closes, or at once when the Pocket's menu opens, because that is the way to quit.
  A cheat file goes whole to `<file>.new` first and then to the file itself, so one of the two is complete wherever a quit or an empty battery stops it. At the next start a file that
  was stopped is finished from the `.new` one. After a failed save of a cheat file the switches stay as you set them. The message says what is wrong and what to do,
  with the step and the error's number behind it. The list can be scrolled during a save; other buttons count after it. The old header is cleared first and the new one written last. Until Cheat Manager is started again a core sees no cheats
  then, never wrong ones.
- **Buttons:** every press counts once (a button that flickers for up to some 20 ms is still one press), on the page that was on the screen when it was pressed. When a page closes, the next one's name and "Reading..." or "Saving..." are there at once, and what is pressed before that page can be used is
  forgotten. A button that is held repeats, but time in which the program did something else is no part of that.
- **Reading:** up to 24 KB a command, because a command takes the card far longer than the bytes do.
- **A card that is slow or gives errors** (0.4.2 lost the list of games on one): one command ends before the next one
  begins, however long it takes, because a second one would change what the first one reads or writes. After 3 seconds the page says so. An error is tried up to six times.
  If it stays, the page is "SD card error" and nothing is written. Error 4, a name or place the Pocket refuses, has a page of its own. Only error 3 means that a file isn't there. The picture's memory can only be written, never read.
- **A file that isn't ours** or is damaged is left alone.
- **Limits:** the first 2,400 cheats of a list, and with a console file 132,096 bytes: 8 for each code, one more than its length for each name. The rest stays in the file as it is. Also names of 255 characters (at least 33 when a long list has only long names), lines of 1,023 characters, except those with codes: these can have any length. On the simulated hardware a list of 97 KB opens in 0.7 s, one of 297 KB in 2 s.
- Analogizer Toolbox showed that a utility core can write files for other cores. None of its code is used.
