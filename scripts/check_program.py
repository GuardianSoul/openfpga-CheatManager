#!/usr/bin/env python3
"""Check the program (fw/cheats.c) on this PC, with a made-up SD card.

  check_program.py [--rounds N]

A second reader and writer of the lists and of the core's file, in Python, says what must be on the card after every step:
  consoles   the shipped console file and made-up ones: other code shapes, text codes, end codes, ids by pattern, file name
             or none; the list's folder names it; bad console files, and folders without one, are refused
  lists      .cht (either key order) and text lists: names, codes, unknown code types, the game from the list or its name
  sessions   random lists, cheats switched on and off, which saves by itself; games switched off or opened again from the
             overview; the choices come back after a restart
  cut        the card pulled out, or the core quit, at every write: the next start has the old choices or the new ones, never none or wrong ones
  trouble    a card that is slow, gives errors for a moment or for good, or is pulled out: nothing is lost, no command begins before
             the one before it has ended, and the page says so
  foreign    a file that is not ours, or damaged, is not overwritten
  picture    after every step the points are the page's texts, drawn here from the two fonts on their own; long names move;
             every message fits; the buttons named at the bottom are the ones that do something
Then planted faults in the program, each of which must be found.
"""
import argparse, ctypes, multiprocessing, random, re, struct, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import font
from build import PLATFORMS

REPO = Path(__file__).resolve().parents[1]; FW = REPO / 'fw'
DIR = '/Assets/cheats/common/'
UP, DOWN, LEFT, RIGHT, A, B, X, Y, START = 1, 2, 4, 8, 16, 32, 64, 128, 1 << 15; ALL = [X, UP, A]         # ALL: on the page of the cheats, all off or on
READ, GETFILE, OPEN, WRITE = range(4)


LARGE, SMALL = font.read_large(), font.small(); BITS = 288                # a row of points: 9 words, the leftmost point in the highest bit
WAIT = 1 << 30                                                       # WAIT | n: n frames without a button


def words(s, x, base, small, end=None):
    """{row: points} of a text from x with its baseline under row base - 1; with end, only the letters that end there."""
    out = {}
    for c in s:
        step, rows = (SMALL if small else LARGE)[c if ' ' <= c <= font.GAP else '?']
        if end is not None and x + step > end: break
        for i, v in enumerate(rows):
            y = base - (font.SMALL_BASE if small else font.LARGE_BASE) + i
            if v: at = BITS - x - (5 if small else 32); out[y] = out.get(y, 0) | (v << at if at >= 0 else v >> -at)
        x += step
    return out, x


WIDE, MENU = 12, 69           # where the lines start: on the platforms' page as in the Pocket's own menus
def buttons(s, x=12):
    """The bottom line: words with their baseline under row 8; A, B, X and Y on their own are white discs of 11 points with the letter in black."""
    out = {}
    for w in re.split(r'(?<![^ ])([ABXY])(?= )', s):
        if w in ('A', 'B', 'X', 'Y'):
            ink, _ = words(w, x + 3, 9, 1)
            for y, n in enumerate((5, 7, 9, 11, 11, 11, 11, 11, 9, 7, 5)): out[y] = out.get(y, 0) | ((1 << n) - 1 << BITS - x - 11 + (11 - n) // 2) & ~ink.get(y, 0)
            x += 12
        else: ink, x = words(w, x, 9, 1); out = both(out, ink)
    return out, x


def both(*parts):
    out = {}
    for p in parts:
        for y, v in p.items(): out[y] = out.get(y, 0) | v
    return out


def small(s): return sum(SMALL[c][0] for c in s)
def wide(s): return sum(LARGE[c if ' ' <= c <= font.GAP else '?'][0] for c in s)


# the switch: a circle of 30 x 30 pixels, from pixel 753 and pixel row 6 of its line; the ring's hole is 24 wide
@lru_cache(None)
@lru_cache(None)
def circle(full):
    """the switch, 10 x 10 points: each has its middle in a circle around the middle of all; full, or only those at its edge"""
    d = [[(x - 4.5) ** 2 + (y - 4.5) ** 2 <= 4.8 ** 2 for x in range(10)] for y in range(10)]; at = lambda x, y: 0 <= x < 10 and 0 <= y < 10 and d[y][x]
    return [[d[y][x] and (full or not all(at(x + a, y + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))) for x in range(10)] for y in range(10)]


@lru_cache(4096)
def line_points(text, chosen, moved, switch, left=12, tiny=False, end=255):
    size, base, dot = (small, 11, 6) if tiny else (wide, 21, 12); room = (240 if switch else end) - left; dots = not chosen and size(text) > room
    if dots:                        # the middle goes: as many letters as fit in half, three points, as many of the last ones as fit after them
        n = next(i for i in range(len(text)) if size(text[:i + 1]) > room // 2 - 6); used = size(text[:n]) + dot
        end = next(text[i:] for i in range(n, len(text)) if text[i] != ' ' and used + size(text[i:]) <= room)
        t = both(words(text[:n], left, base, tiny)[0], words('...', left + size(text[:n]), base, tiny)[0], words(end, left + used, base, tiny)[0])
    else: t = words(text, left - moved, base, tiny)[0]
    mask = (1 << BITS - left) - (1 << BITS - left - room)
    return {y: v & mask for y, v in t.items()}


@lru_cache(256)
def id_points(text, pos):
    x = 13; rows = {}
    for i, c in enumerate(text): rows = both(rows, {y + 28: v for y, v in words(c, x + 16 * i + (17 - LARGE[c][0]) // 2, 21, 0)[0].items()})
    for k in range(5): n = 2 * k + 1; b = lambda y: {y: (1 << n) - 1 << BITS - (x + 16 * pos + 7 - k) - n}; rows = both(rows, b(18 + k), b(56 + 2 + 4 - k))
    return rows


SOME, FULL = 12, 14             # rows of a list with a message under it, and without
CALM = ('', 'The SD card is slow. Please wait...', 'Turn all cheats of this game off?', 'A cheat file was removed from the SD card.', 'Missing a game? Add it by pressing the Analogue button,', "Enter the code from the game's disc, card or box.", 'Cheats need a game core that supports Cheat Manager.', 'More in HOW-TO-ADD-CHEATS.txt, on the SD card')       # what is no error, so not on red
ALL_OFF = 'X Turn All Off    B Keep'
KEYS = ('1234567890', 'QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM')
def key_place(r, i): return (267 - 24 * len(KEYS[r])) // 2 + 24 * i, 140 + 20 * r
class Screen:
    """The page as texts: line[i] and switch[i] (0 none, 1 off, 3 on) of the seven lines, or in a list (tiny) the title and 12, 14 without a message; shape[i] the switch's points (3 a disc), two notes, the bottom line and the text at its right; its points are checked here."""
    def __init__(self, get):
        t = bytes(get('host_line', ctypes.c_uint8 * 5120)); part = [t[i:i + 256].split(b'\0')[0].decode('latin1') for i in range(0, 5120, 256)]; self.tiny = get('small_rows', ctypes.c_uint32).value; self.help = get('lifted', ctypes.c_uint32).value == 20
        self.note, self.right, self.bottom, self.corner = part[15:17], part[17], part[18], part[19]; self.line = part[:7] if not self.tiny else part[:SOME + 1] if self.note[0] else part[:FULL + 1]
        self.pill, self.grey, self.moved, top, size = (get(n, ctypes.c_uint32).value for n in ('host_pill', 'host_grey', 'move_at', 'host_bar', 'host_switches')); top, size, switches = top & 255, top >> 8, size; self.bar = (top, size); note = self.grey >> 19 & 1; self.moved *= not self.grey >> 20 & 1; assert note == bool(self.note[0]), ('message', note, self.note); assert self.grey >> 16 & 1 == self.tiny; self.red = self.grey >> 17 & 3; self.typing = self.grey >> 20; self.grey &= 0xFFFF; assert self.typing <= 1 and (not self.typing or self.tiny and self.pill == 8 and self.line[8].startswith('Search:  ')), 'typing'; assert self.red == (2 if self.note[0].startswith('Then turn on ') or self.note in (MISSING, NEEDS, MORE, ONLY) else self.note[0] not in CALM), ('red', self.red, self.note); assert not self.grey >> len(self.line), ('grey', self.grey)
        left = self.left = MENU if self.line[0] == 'Platforms' else WIDE; assert self.pill == 15 or self.pill >> 4 == (left == MENU), ('pill', self.pill, self.line); self.pill &= 15
        self.shape = [switches >> 2 * i & 3 for i in range(len(self.line))]; assert not switches >> 2 * len(self.line) and (self.tiny or not any(self.shape))
        self.switch = [s and s ^ 2 * (i == self.pill) for i, s in enumerate(self.shape)]
        p = bytes(get('host_points', ctypes.c_uint32 * 2560)); maps = get('host_map', ctypes.c_uint32 * 2); place = [maps[i // 7] >> 4 * (i % 7) & 15 for i in range(14)]; assert not self.tiny or 0 not in place and len(set(place)) == 14, place
        def row(y):                     # which row of the points is seen there
            if note and 198 <= y < 226: return 256 + y - 198
            k, r = divmod(y - 22, 14); return (240 if place[k] == 15 else 8 + 14 * place[k]) + r if self.tiny and 22 <= y < 218 else y
        self.points = b''.join(p[36 * row(y):36 * row(y) + 36] for y in range(240))
        if not self.bottom and not self.note[0]: return            # before the first page
        assert buttons(self.bottom)[1] <= 262 and (not self.right or buttons(self.bottom)[1] + 6 <= 261 - small(self.right)), ('too wide', self.bottom, self.right)
        tint = get('host_tint', ctypes.c_uint32).value; x0, x1 = tint & 511, tint >> 9 & 511; at = {k[0]: buttons(self.bottom[:self.bottom.index(k)])[1] for k in ('X Options', 'Y Search', 'B ') if k in self.bottom}       # Options, the two settings, Search
        spans = {(0, 0): (False, False), (at.get('X'), at.get('Y', at.get('B'))): (True, False), (at.get('Y'), at.get('B')): (False, True), (at.get('X'), at.get('B')): (True, 'Y' in at)}; assert (x0, x1) in spans and not tint >> 20, ('yellow', x0, x1, self.bottom, at)
        self.yellow = spans[x0, x1][0], tint >> 18 & 1, tint >> 19 & 1, spans[x0, x1][1]
        if any(self.yellow[1:3]): assert self.line[0] == 'Options'
        self.tint = x0, x1
        if self.corner: assert self.tiny and self.line[0] and 12 + small(self.corner) < 200, self.corner
        for t, room in ((self.note[0], 250), (self.note[1], 250)): assert sum(SMALL[c][0] for c in t) <= room, ('too wide', t)
        far = small if self.tiny else wide; steps = [t for t in self.line if not self.tiny and re.match('[123][.]|' + font.GAP, t) or self.help and re.match('[1-5][.]|' + font.GAP, t)]     # numbered steps: all texts start in the same column
        assert len({far(re.match('[1-5.' + font.GAP + ' ]*', t)[0]) for t in steps}) <= 1 or self.line[1] and not self.help, ('not lined up', steps)
        if steps and (self.help or not self.line[1]): assert wide(self.line[0]) <= 243 and all(far(t) <= 243 for t in self.line[1:]), ('too wide', self.line)
        assert self.pill == 15 or 1 <= self.pill < len(self.line) and self.line[self.pill]
        if self.pill < 15 and self.shape[self.pill] and self.bottom != ALL_OFF: grey = self.grey >> self.pill & 1; assert re.sub('^X Options +(Y Search +)?(?=B )', '', self.bottom).startswith('B ' if grey or self.note[0] == 'Too many cheats on.' else ('A Turn Off', 'A Open', 'X Turn') if self.switch[self.pill] == 3 else 'A Turn On'), self.bottom
        tags = get('tags', ctypes.c_uint32 * 32); at = get('side_at', ctypes.c_uint32).value; self.side = [struct.pack('<I', tags[at + i]).rstrip(b'\0').decode('latin1') if t and at + i < 32 else '' for i, t in enumerate(self.line[1:])] if left == MENU else []
        want = {}
        def band(n, rows): want.update({2 + 28 * n + y: v for y, v in rows.items()})
        busy = not self.tiny and self.line[4].strip(font.GAP + ' ') == 'Reading...'                 # that text is 10 points up, in the middle of the screen
        if self.help:                   # a large title, and small steps in the middle between it and the message
            count = sum(map(bool, self.line[1:])); assert all(self.line[1:count + 1]) and self.pill == 15 and not any(self.shape); two = next((i for i in range(1, count + 1) if self.line[i][0] == font.GAP), 0); tall = 20 * (count - 1) - 6 * (two > 0)       # two: the second line of a step
            at = [2] + [103 - tall // 2 + 20 * i - 6 * (0 < two <= i + 1) for i in range(count)]
            for i, y0 in enumerate(at): want.update({y0 + y: v for y, v in line_points(self.line[i], False, 0, 0, left, bool(i)).items()})
        else:
          for i in range(len(self.line)): want.update({((8 + 14 * i if i else 2) if self.tiny else 2 + 28 * i) + y - 10 * (busy and i == 4): v for y, v in line_points(self.line[i], i == self.pill, self.moved if i == self.pill else 0, self.shape[i], left, bool(self.tiny)).items()})
        if self.corner: want.update({2 + y: v for y, v in both(line_points(self.line[0], False, 0, 0, left, True, 255 - small(self.corner)), words(self.corner, 261 - small(self.corner), 11, 1)[0]).items()})
        if self.typing:                 # the keys, one of them black on white; and the cursor behind the text
            lit = lambda x, y: self.points[36 * y + 4 * (x >> 5) + 3 - (x % 32 >> 3)] >> 7 - x % 8 & 1; at = [(r, i) for r, k in enumerate(KEYS) for i in range(len(k)) if lit(key_place(r, i)[0] + 12, key_place(r, i)[1])]; assert len(at) == 1, ('keys', at); self.key = KEYS[at[0][0]][at[0][1]]; assert not any(self.line[9:]) and not self.line[7]
            for r, k in enumerate(KEYS):
                for i, c in enumerate(k):
                    x, y = key_place(r, i); ink = words(c, x + (24 - small(c)) // 2 + 1, 12, 1)[0]
                    for q in range(16): e = max(0, 4 - min(q, 15 - q)); m = (1 << 20 - 2 * e) - 1 << BITS - x - 22 + e; want[y + q] = want.get(y + q, 0) | (m & ~ink.get(q, 0) if (r, i) == at[0] else ink.get(q, 0))
            for q in range(10): want[122 + q] = want.get(122 + q, 0) | 1 << BITS - 1 - (13 + small(self.line[8]))
        for i, t in enumerate(self.side): want.update({2 + 28 * (i + 1) + y: v | want.get(2 + 28 * (i + 1) + y, 0) for y, v in words(t, 12, 17, 1)[0].items()})
        if self.line[0] == 'Which game?':
            row = struct.unpack('>9I', struct.pack('>9I', *struct.unpack('<9I', self.points[36 * 76:36 * 77]))); top = sum(v << 32 * (8 - k) for k, v in enumerate(row))   # the arrow's tip row says where it is
            x = BITS - top.bit_length() - 7 if top else 0; first = 13
            for y in range(58, 142): want.pop(y, None)
            want.update({58 + y: v for y, v in id_points(self.line[3], (x - first) // 16).items()})
        if len(self.line) <= FULL: band(7, both(words(self.note[0], 12, 9, 1)[0], words(self.note[1], 12, 21, 1)[0]))
        band(8, both(buttons(self.bottom)[0], words(self.right, 261 - small(self.right), 9, 1)[0]))
        self.line = [t.replace(font.GAP, '') for t in self.line]
        if not self.right and not re.fullmatch(r'\d+ of \d+', self.corner): self.right = self.corner        # a long code
        for y in range(240):
            got = sum(v << 32 * (8 - k) for k, v in enumerate(struct.unpack('<9I', self.points[36 * y:36 * y + 36])))
            assert got == want.get(y, 0), ('picture, row', y, self.line, hex(got), hex(want.get(y, 0)))


def picture(s):
    """The page as the core shows it, 267 x 240 bytes: 0, 128 or 255, 192 for red and 64 for blue."""
    out = bytearray(267 * 240)
    for y in range(240):        # without the switches
        line, r = divmod(y - 2, 28); high, inset = 26, [9, 7, 5, 4, 3, 2, 2, 1, 1] + [0] * 4
        if s.tiny: line, r = max(0, (y - 8) // 14), (y - 8) % 14; line = 14 if line > 14 else line; high, inset = 14 if 21 < y < 218 else 0, [4, 3, 2, 1, 0, 0, 0]
        row = struct.unpack('<9I', s.points[36 * y:36 * y + 36]); g = s.grey >> line & 1 if line >= 0 and not (s.tiny and y >= 218) else 0; e = inset[min(r, high - 1 - r)] if r < high else 0
        for x in range(267):
            p = row[x >> 5] >> (31 - x % 32) & 1; pill = line == s.pill and r < high and (53 if s.left == MENU else 4) + e <= x < 263 - e; out[267 * y + x] = 128 if p and x < 264 and g else (255 if p else 64 * pill) if s.typing else 200 if p and not pill and (s.tint[0] <= x < s.tint[1] if y >= 226 else s.tiny and line in (1, 2) and s.yellow[line]) else 255 * (p ^ (line == s.pill and r < high and (53 if s.left == MENU else 4) + e <= x < 263 - e))
        if s.bar[0] <= y < sum(s.bar): out[267 * y + 265] = out[267 * y + 266] = 255
        if s.red and 197 <= y < 224:
            k = max(0, 4 - min(y - 197, 223 - y))
            for x in range(4 + k, 263 - k): out[267 * y + x] = out[267 * y + x] or (64 if s.red == 2 else 192)
    return bytes(out)


def pixels(s):
    """The picture as the Pocket gets it, 800 x 720, with the switches."""
    p = picture(s); out = bytearray()
    for y in range(240): row = p[267 * y:267 * y + 267]; out += bytes(row[x // 3] for x in range(800)) * 3
    for line, kind in enumerate(s.shape):
        for y in range(30 if kind else 0):
            for x in range(30):
                v = circle(kind == 3)[y // 3][x // 3]; out[800 * (30 + 42 * line + y) + 753 + x] = 128 if v and s.grey >> line & 1 else 255 if v != (s.pill == line) else 0
    return bytes(out)


def looks(s, line):
    """The switch of a line as it is on the screen: a circle of the letters' own points, the same all around, in the middle of its line, and as large on as off; white inside is on, black inside is off."""
    p, chosen, grey = pixels(s), s.pill == line, s.grey >> line & 1; ink, paper = (0, 255) if chosen else (255, 0); ink = 128 if grey else ink; full = (s.switch[line] == 3) != chosen
    top = 24 + 42 * line; area = [p[800 * (top + y) + 747:800 * (top + y) + 789] for y in range(42)]; inside = [[area[6 + y][6 + x] for x in range(30)] for y in range(30)]
    assert inside == inside[::-1] == [l[::-1] for l in inside] == [list(l) for l in zip(*inside)], ('not round', line)
    want = circle(full)
    for y in range(30):
        for x in range(30): assert inside[y][x] == (ink if want[y // 3][x // 3] else paper), ('switch', line, full, chosen, x, y, inside[y][x])
    assert inside[15][15] == ((ink if full else paper) if grey else 255 if s.switch[line] == 3 else 0) and all(area[y][x] == paper for y in range(12, 30) for x in (0, 5, 36)), ('switch', line, 'on' if s.switch[line] == 3 else 'off')


def session(lib, card, steps, lists, cut=None, console=None, first=False, no_folder=False, trouble=None, live=None, torn=None, timed=None):
    """One run of the program: steps are buttons or ('pick', list); first: the first pick was made before the start.
    trouble(nth command, kind, file) gives the frames it takes and an error, 0 for none.
    live: a list whose first item becomes the card itself; torn: what a list holds after a write that said all was well.
    With console, lists has short names in one folder and console is that folder's console file.
    timed: (presses, us a row takes to draw, us a command takes): the time runs, and a press is (at, until, buttons) in us. Then the second thing that comes back is
    the presses with when the program took or forgot them, and what was on the screen from when on.
    Returns (card, screens before each step, last screen, wrong commands)."""
    full = lambda k: DIR + 'test.system' if k == console else k if k[0] == '/' or not console else DIR + 'test/' + k
    lists, steps = {full(k): v for k, v in lists.items()}, [('pick', full(s[1])) if isinstance(s, tuple) and s[0] == 'pick' else s for s in steps]
    l = ctypes.CDLL(str(lib)); u = ctypes.c_uint32
    AT, IT = ctypes.CFUNCTYPE(u, u, u, u, ctypes.c_void_p, u), ctypes.CFUNCTYPE(u, ctypes.POINTER(u))
    card, slots, todo, screens, log, writes = {k: bytearray(v) for k, v in card.items()}, {}, list(steps), [], [], [0]
    failed, nth, slow = [], [0], [0]
    if live: live[0] = card

    def screen_notes(): return bytes((ctypes.c_uint8 * 4864).in_dll(l, 'host_line'))[256 * 15:256 * 16].split(b'\0')[0].decode()

    def screen():
        return Screen(lambda name, kind: kind.in_dll(l, name))

    # What a Pocket does (picocomputer/rp6502, src/host/pocket/README.md, measured with OS 2.6; Analogue's documentation)
    size_of = lambda name: len(card[name] if name in card else lists[name])

    def slot_size(slot): return size_of(slots[slot]) if slots.get(slot) and (slots[slot] in card or slots[slot] in lists) else 0

    def apf(kind, slot, off, ram, n):
        name = ctypes.string_at(ram, 256).split(b'\0')[0].decode() if kind == OPEN else slots.get(slot); k = nth[0]; nth[0] += 1
        if u.in_dll(l, 'host_crossed').value: failed.append(AssertionError('a command before the end of the one before it'))
        if trouble:
            want = "The SD card doesn't answer." if slow[0] > 1802 else 'The SD card is slow. Please wait...' if slow[0] > 182 else None; got = screen_notes()
            if want and got == want:
                try: screens.append(screen())
                except Exception as x: failed.append(x)
            if want and got != want: failed.append(AssertionError(('slow card', slow[0], got)))
            e = trouble(k, kind, name)[1]; slow[0] = u.in_dll(l, 'host_slow').value = trouble(k + 1, None, None)[0]
            if e > 9 and slot in slots: slots[slot] = None         # and the file is closed with it
            if e and kind == READ: ctypes.memset(ram, 0xEE, n)           # what was read then is anything
            if e: return e % 10
        if kind == WRITE and todo and isinstance(todo[0], tuple) and todo[0][0] == 'busy':      # a button during a save
            u.in_dll(l, 'host_during').value |= todo.pop(0)[1]
            try: screens.append(screen())
            except Exception as e: failed.append(e)
        if kind == OPEN:
            raw = ctypes.string_at(ram, 264); name = raw[:256].split(b'\0')[0].decode(); flags, size = struct.unpack('>II', raw[256:])     # numbers, not bytes
            if not re.match(f'/(Assets|Saves)/({"|".join(PLATFORMS)})/', name): return 4          # "malformed path"; Analogue: only in the folders of the platforms in core.json. a Pocket, 2026-12-23
            if name in lists and lists[name] is None: return 1          # a card that can't be read there
            if name in lists and not flags & 3: slots[slot] = name; told(slot); return 0
            new = name not in card
            if new and not flags & 1: return 3
            if new and (flags & 3 == 1 or no_folder): slots[slot] = None; return 1          # says created, makes nothing
            if flags and cut is not None and writes[0] >= cut: return 5
            writes[0] += bool(flags)
            f = card.setdefault(name, bytearray())
            if flags & 2: del f[size:]; f.extend(b'\xA5' * (size - len(f)))      # new room holds anything
            slots[slot] = name; told(slot); return int(new)
        if slot not in slots: return 1
        if not slots[slot]: return 2
        name = slots[slot]
        if kind == GETFILE: ctypes.memmove(ram, name.encode().ljust(256, b'\0'), 256); return 0
        f = card[name] if name in card else lists[name]
        if n & 3 or off + n > len(f):               # APF would take a part of it, or write at the file's end
            log.append(f'command {kind} {off}+{n} of {len(f)}'); return 2
        if kind == READ: ctypes.memmove(ram, bytes(f[off:off + n]), n); return 0
        if cut is not None and writes[0] >= cut: return 2
        writes[0] += 1; f[off:off + n] = ctypes.string_at(ram, n)
        if torn and name.endswith('.cht'): f[:] = torn
        return 0

    def told(slot): u.in_dll(l, 'host_opened').value = slot_size(slot)

    def step(size):
        if not todo: return 1 << 31
        try: screens.append(screen())
        except Exception as e: failed.append(e); return 1 << 31
        s = todo.pop(0)
        if isinstance(s, tuple) and s[0] == 'menu': u.in_dll(l, 'host_menu').value = s[1]; return WAIT
        if isinstance(s, tuple) and s[0] == 'busy': raise AssertionError('no command to press a button in')
        if isinstance(s, tuple) and s[0] == 'put': card[s[1]] = bytearray(s[2]); return WAIT
        if isinstance(s, tuple): slots[10] = s[1]; size[0] = size_of(s[1]); return 1 << 16 | 10
        return s
    a, i, z = AT(apf), IT(step), ctypes.CFUNCTYPE(u, u)(slot_size)
    ctypes.c_void_p.in_dll(l, 'host_size').value = ctypes.cast(z, ctypes.c_void_p).value
    ctypes.c_void_p.in_dll(l, 'host_apf').value = ctypes.cast(a, ctypes.c_void_p).value
    ctypes.c_void_p.in_dll(l, 'host_input').value = ctypes.cast(i, ctypes.c_void_p).value
    if first: slots[10] = todo.pop(0)[1]; told(10)
    if trouble: slow[0] = u.in_dll(l, 'host_slow').value = trouble(0, None, None)[0]
    if timed:
        P, S = u * 5 * 64, (ctypes.c_uint8 * 772) * 512; p, n = P.in_dll(l, 'host_press'), len(timed[0]); u.in_dll(l, 'host_presses').value = n; u.in_dll(l, 'host_timed').value = 1; u.in_dll(l, 'host_row_us').value = timed[1]; u.in_dll(l, 'host_card_us').value = timed[2]
        for i, x in enumerate(timed[0]): p[i][:3] = x
    l.host_run()
    if failed: raise failed[0]
    if timed:
        assert not u.in_dll(l, 'host_torn').value, 'drawn over a line that is on the screen'
        seen = [bytes(x) for x in S.in_dll(l, 'host_seen')[:u.in_dll(l, 'host_seens').value]]; assert len(seen) < 512; z = lambda b: b.split(b'\0')[0].decode('latin1')
        screens = [tuple(x) for x in p[:n]], [(struct.unpack('<I', x[:4])[0], z(x[4:260]), z(x[260:516]), z(x[516:])) for x in seen]
    return {k: bytes(v) for k, v in card.items()}, screens, screen(), log


def _child(q, args):
    try: q.send(session(*args))
    except AssertionError as e: q.send(e)


def run(*args):                      # a process each: the program's variables start from the image
    a, b = multiprocessing.Pipe(False); p = multiprocessing.Process(target=_child, args=(b, args)); p.start(); b.close()
    if not a.poll(20): p.kill(); raise AssertionError('the program hangs')
    try: r = a.recv()
    except EOFError: raise AssertionError('the program crashed')
    p.join()
    if isinstance(r, AssertionError): raise r
    assert not r[3], r[3]; return r


class Console:
    """docs/console-files.md, read on its own."""
    def __init__(self, text):
        v = dict((k.strip(), x.strip()) for k, x in (l.split('=', 1) for l in text.splitlines() if '=' in l and not l.lstrip().startswith(('#', ';'))))
        self.text, self.name, self.tag, self.file = text.encode(), v['name'], v['tag'].encode().ljust(4, b'\0'), DIR + v['file']
        self.max, self.id, self.is_text = int(v.get('max', 64)), v['id'], v['code'][:3] == 'tex'; self.start = v.get('start', '')
        self.a, self.b = (0, 0) if self.is_text else map(int, (v['code'] + '+0').split('+')[:2])
        self.end = tuple(int(x, 16) for x in v['end'].split()) if 'end' in v else None
        self.types = set(range(256))
        if 'types' in v:
            self.types = set()
            for t in v['types'].split(): lo, hi = (t.split('-') * 2)[:2]; self.types |= set(range(int(lo, 16), int(hi, 16) + 1))

    def usable(self, code): return self.is_text or self.a < 2 or code[0] >> 4 * (self.a - 2) & 255 in self.types

    def saved(self, codes): return codes + ([self.end] if self.end and codes[-1] != self.end else [])


PLAYSTATION = Console((REPO / 'consoles/playstation.system').read_text())
CONSOLES = [PLAYSTATION, PLAYSTATION] + [Console(f'name = {n}\ntag={t}\n; a remark\nfile = {f}.bin\nid = {i}\ncode = {c}\n{x}') for n, t, f, i, c, x in (
    ('Test Handheld', 'NDS', 'nds', 'XXXX(.9)', '8+8', 'end = D2000000 00000000\nmax = 40'), ('Cartridge', 'SNES', 'snes', 'filename', '8', ''), ('Letters', 'NES', 'nes', 'filename', 'text', 'max=12'),
    ('Nine digits', 'GB', 'gb-1', 'none', '8+1', 'types = 00-7F'), ('Six and two', 'X', 'x', 'AXX9-99', '6+2', 'types = 7E 7f\nstart = Q0Z'))]


def name_sum(name):
    """docs/cheat-file.md: the sum of the name of the file a game is started with."""
    h = 0
    for c in name: h = (h * 33 + c) & 0xFFFFFFFF
    return h


def named(key, check): return key + (f'#{check:08X}' if check else '')


def check_of(data, con):
    """The list's own "; game =" line: the last one counts, for consoles whose ids leave room for the sum."""
    found = re.findall(rb'(?m)^[ \t]*;[ ]*game[ ]*=[ ]*([^\r\n]*?)[ \t]*\r?$', data, re.I)
    return name_sum(found[-1]) if found and con.id not in ('none', 'filename') and len(re.sub('[()]', '', con.id)) < 12 else 0


def parse(data, con=None):
    """The core's file by docs/cheat-file.md, strictly: {id: (codes, name)}."""
    con = con or PLAYSTATION
    if not data or data[:4] == bytes(4): return {}
    assert data[:8] == b'CHT1' + con.tag, 'header'
    table, games, size = struct.unpack('<III', data[8:20])
    assert table == 32 and size == len(data) and data[20:32] == bytes(12), 'header fields'
    out, end = {}, 32 + 32 * games
    for g in range(games):
        e = data[32 + 32 * g:64 + 32 * g]; key = named(e[:12].rstrip(b'\0').decode(), struct.unpack('<I', e[12:16])[0]); assert '#' not in key or all('#' in k for k in out), 'named games come first'; off, n, total, nm = struct.unpack('<4I', e[16:])
        assert key not in out and nm == end and off >= end + 32 and off % 4 == 0 and 0 < n <= con.max, ('entry', key, off, end, n)
        w = struct.unpack(f'<{2 * n}I', data[off:off + 8 * n]); assert sum(w) & 0xFFFFFFFF == total, 'sum'
        out[key] = (list(zip(w[::2], w[1::2])), data[nm:nm + 32].rstrip(b'\0').decode(), data[nm + 32:off].rstrip(b'\0').decode()); assert off == nm + 32 + (len(out[key][2]) // 4 * 4 + 4 if out[key][2] else 0); end = off + 8 * n
    assert end == size, 'length'
    return out


OTHER = [0x31, 0x1F, 0xC0, 0xC1, 0xC2, 0x90, 0x00, 0xD4, 0x81, 0x22, 0x51]


def make_id(r, con):
    if con.id == 'none': return ''
    if con.id == 'filename': return None
    pat = con.id.replace('(', '').replace(')', '') if r.random() < .5 else con.id.split('(')[0]     # with or without the optional end
    return ''.join(r.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') if c == 'A' else r.choice('0123456789') if c == '9' else r.choice('0123456789BCDGHZ') if c == 'X' else c for c in pat)


def make_list(r, con, key, title, kind):
    """(file name, bytes, [(name, codes, usable, blank)], the game's id if the list or its name tells it)"""
    cheats = []
    def one(good=True):
        if con.is_text: s = ''.join(r.choice('APZLGITYEOXUKSVN') for _ in range(r.choice((6, 8)))); b = s.encode().ljust(8, b'\0'); return struct.unpack('<II', b)
        top = r.choice(sorted(con.types) if good else [x for x in OTHER if x not in con.types] or [0])
        return ((top << 4 * (con.a - 2) | r.getrandbits(4 * (con.a - 2)), r.getrandbits(4 * con.b) if con.b else 0))
    for i in range(r.randint(1, 60)):
        codes = [one() for _ in range(r.choice((1, 1, 2, 3, 5, 9, 41)))]; ok = True
        if r.random() < .15 and len(con.types) < 256: codes[r.randrange(len(codes))] = one(False); ok = False
        if con.end and r.random() < .4: codes[-1] = con.end
        name = f'{r.choice(["Infinite Health", "Max Gil", "No battles (hold L1)", "Player 1: all items, " + "x" * 30])} {i}'
        if r.random() < .05: name = f'{i} name \x01~'
        cheats.append([name, codes, ok, False])
    if r.random() < .3: cheats[0][3], cheats[0][2] = True, False     # a value the user must fill in
    for c in cheats: c[2] = c[2] and len(con.saved(c[1])) <= con.max
    nl = r.choice(('\n', '\r\n')); low = r.random() < .5; out = []
    def cd(c, sep, blank):
        if con.is_text: t = struct.pack('<II', *c).rstrip(b'\0').decode(); t = '?' + t[1:] if blank else t; t = t[:4] + '-' + t[4:] if sep != ' ' else t
        else:
            t = f'{c[0]:0{con.a}X}'; w = '?' * con.b if blank else f'{c[1]:0{con.b}X}'
            if not con.b: t = t[:-1] + '?' if blank else t[:4] + '-' + t[4:] if sep == '+' and int(t[:4], 16) else t
            else: t += sep + w
        return t.lower() if low else t
    if kind == 'cht':
        file = f'{title}{f" [{key}]" if key and r.random() < .5 else ""}.cht'
        out.append(f'cheats = {len(cheats)}')
        for i, (n, c, ok, blank) in enumerate(cheats):
            q = [f'cheat{i}_desc = "{n}"', f'cheat{i}_code = "' + '+'.join(cd(x, r.choice('+ '), blank and k == 0) for k, x in enumerate(c)) + '"', f'cheat{i}_enable = false']
            if r.random() < .3: q[0], q[1] = q[1], q[0]
            out += q + ['']
    else:
        file = r.choice([f'{title}.txt'] + ([key.replace('_', '-').replace('.', '') + '.txt', key.lower() + ' cheats.txt'] if key and '9' in con.id.split('(')[0] else []))
        if key and r.random() < .5: out.append(f'[{key}]')
        if r.random() < .3: out += ['; a remark', '// another', '#A heading without codes']
        for n, c, ok, blank in cheats:
            out += [r.choice(('#{}', '[{}]', '"{}"') + (() if con.is_text else ('{}', '  {}  '))).format(n)] + [cd(x, r.choice((' ', '  ', '\t')) if con.b else r.choice(' +'), blank and k == 0) for k, x in enumerate(c)] + ['']
    if r.random() < .3: out.insert(r.randrange(2), r.choice(('; game = Game (USA)', ';GAME=Game (USA) (Rev 1)', '; Game =  Pok\xe9mon', '; gamer = x', '; game')))
    text = nl.join(out) + r.choice(('', nl))
    known = key
    if con.id == 'filename': known = f'{zlib.crc32(file.rsplit(".", 1)[0].lower().encode()):08X}'
    elif key and not ((kind != 'cht' and f'[{key}]' in text.splitlines()) or f'[{key}]' in file or ('9' in con.id.split('(')[0] and any(k in file.upper() for k in (key, key.replace('_', '-').replace('.', ''))))): known = None
    return file, text.encode('latin1'), cheats, known


def enter(con, key):
    """Buttons that set the game page, as it first comes up, to key."""
    pat = con.id.replace('(', '').replace(')', ''); opt = con.id.find('(') if '(' in con.id else 99
    s, places = [], [i for i, c in enumerate(pat) if c in 'A9X' and i < len(key)]; row = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    for n, p in enumerate(places):
        if n: s.append(RIGHT)
        d = row.index(key[p]) - (row.index(con.start[p]) if con.start[p:] else -1 if p >= opt else row.index('A' if pat[p] == 'A' else '0')); s += [UP] * d if d >= 0 else [DOWN] * -d
    return s + [A]


def shown(name):
    return ''.join(c if ' ' <= c <= '~' else '?' for c in name.strip())[:255].strip()


GAMES = DIR + 'games.txt'


def listed(card): return [l.split('|')[0] for l in card.get(GAMES, b'').decode().split('\n') if l]


def rows(card, con):
    """the first page's lists: those in games.txt, then others with cheats on"""
    return list(dict.fromkeys(listed(card) + [v[2] for v in parse(card.get(con.file), con).values()]))


def row_title(paths, i):
    name = lambda p: p.rsplit('/', 1)[1].rsplit('.', 1)[0]; t = titled(name(paths[i]))
    return re.split(r'(?<=.)\[', name(paths[i]))[0][:235].rstrip() if any(titled(name(paths[j])) == t for j in (i - 1, i + 1) if 0 <= j < len(paths)) else t


def titled(name):
    """what people see of a file name: without the game's code and the cheat device"""
    name = re.split(r'(?<=.)\[', name)[0][:235].rstrip(); return re.sub(r'(?i)(?<=.)\((GameShark|Game Buster|Xploder|Action Replay|Code Breaker|Game Genie)\)$', '', name).rstrip()


T_OFF, T_PC, T_CORE, T_START, T_LOAD = '1. Turn off the Pocket.', '2. Put its SD card in a PC.', '3. Get a supported game core.', 'Put the card back and start Cheat Manager.', '4. Put the card back and load the list again.'
def page_of(*steps): return [*steps] + [''] * (SOME - len(steps))          # the lines under a help page's title
BY_PLUGIN = page_of(T_OFF, T_PC, T_CORE, '4. In Pocket Sync or pupdate, run the plugin', '   "Update Cheat Files".', '5. ' + T_START)
def ink(s): return [y for y in range(240) if any(s.points[36 * y:36 * y + 36])]          # the rows with something on them
def overview_empty(s):
    assert s.line[0] == 'No cheats found', s.line
    assert s.line[0] == 'No cheats found' and s.pill == 15 and s.line[1:] == BY_PLUGIN and s.note == NEEDS and not s.bottom, (s.line, s.note, s.bottom)


MORE = ['More in HOW-TO-ADD-CHEATS.txt, on the SD card', 'in Assets/cheats/common.']
NEEDS = ['Cheats need a game core that supports Cheat Manager.', 'Own .cht files go in Assets/cheats/common/<platform>.']
MISSING = ['Missing a game? Add it by pressing the Analogue button,', 'going to Core Settings and selecting Load Cheat File.']; REMOVED = ['A cheat file was removed from the SD card.', 'Its cheats are off now.']
def under(s): return s.note == MISSING


# the steps under a page that says what is wrong
FIX = { "Can't use this platform": '3. Reinstall the game core.', "Can't save cheats": '3. Move the old file away.'}
PLACE = ('3. Run the plugin "Update Cheat Files", or move the', '   list to the folder of its platform.')
def fixes(s): return s.line[1:] == (page_of(T_OFF, T_PC, *PLACE, T_LOAD) if s.line[0] in ('Wrong folder', "Can't open this file") else page_of(T_OFF, T_PC, FIX.get(s.line[0], '3. Put another cheat list (.cht) on it.'), '4. ' + T_START if s.line[0] in FIX else T_LOAD))


def one_round(lib, seed):
    r = random.Random(seed); con = r.choice(CONSOLES); path = con.file; sysfile = DIR + 'test.system'; card, want = {}, {}
    keys, titles = [make_id(r, con) for _ in range(4)], ['Game (USA)', 'x', 'Another Game (Europe) (Disc 1) (v1.1)', 'Zelda - Third (GameShark)' if r.random() < .5 else 'Zelda (Game Buster) - Third']
    if r.random() < .3: card[path] = bytes(r.choice((0, 8, 32, 200)))
    lists, disk = {}, {}; rel = lambda f: f[len(DIR):]
    def go(card, steps, files, cut=None, first=False): return run(lib, card, steps, {**disk, **files, sysfile: con.text}, cut, None, first)
    def opened(file, known, state, key): return [('pick', file)] + ([] if known is not None or any(v[2] == rel(file) for v in state.values()) else enter(con, key))
    def overview(s, card, at=None, note=None):              # what must be there with this card
        paths = rows(card, con); state = {v[2] for v in parse(card.get(path), con).values()}; n = len(paths)
        if not n: overview_empty(s); return
        assert s.note == (note or ['', '']), s.note
        at = at if isinstance(at, int) else paths.index(at); top = 0; assert n <= SOME and s.line[0] == con.name and s.pill == at - top + 1, (s.line, s.pill, at, s.note)
        want = [(row_title(paths, i), 3 if paths[i] in state else 0) if i < n else ('', 0) for i in range(len(s.line) - 1)]; assert list(zip(s.line[1:], s.switch[1:])) == want, (s.line, s.switch, want)
        assert s.bottom == ('A Open    X Turn All Off    B Back' if paths[at] in state else 'A Open    B Back') and s.bar[1] == 0
    title_at = lambda p: titled(p.rsplit('/', 1)[1].rsplit('.', 1)[0]); full = lambda v: title_at(v[2])     # what the overview calls it
    for turn in range(r.randint(1, 5)):
        if want and r.random() < .3:                     # somebody deletes a cheat file: at the next start its cheats are off, and it is off the page
            one = r.choice(list(want.values()))[2]; disk.pop(DIR + one); want = {k: v for k, v in want.items() if v[2] != one}; left = [p for p in listed(card) if p != one]
            card, _, last, _ = go(card, [0], {}); assert parse(card.get(path), con) == want and listed(card) == left, 'a deleted file'
            assert last.line[0] == ('Platforms' if left else 'No cheats found') and (not left or last.note == REMOVED), last.note
        n = r.randrange(4); kind = r.choice(('cht', 'txt')); file, data, cheats, known = lists[n] if n in lists and r.random() < .7 else make_list(r, con, keys[n], titles[n], kind); lists[n] = (file, data, cheats, known)
        key = keys[n] if keys[n] is not None else known; title = titled(file.rsplit('.', 1)[0]); file = DIR + r.choice(('test/', 'test/Sub.x/')) + file
        code = key; key = named(key, check_of(data, con)); steps = opened(file, known, want, code); page = len(steps)
        went = next((k for k, v in want.items() if key not in want and k.split('#')[0] == code and v[2] == rel(file)), None) if '#' in ''.join(want) + key else None
        def found(old):                                   # cheats already on: found by their codes, in order (of two with the same codes the first)
            on, at = [False] * len(cheats), 0
            for i, c in enumerate(cheats):
                if c[2] and at < len(old) and old[at:at + len(c[1])] == c[1]: on[i] = True; at += len(con.saved(c[1]))
            return on
        cur, on = 0, found(want.get(went or key, ([], ''))[0]); usable = [bool(c[2]) for c in cheats]; exp = []       # exp: what X does, at each step on the page
        if went and not any(on): went = None              # none of them is in the list any more: the old name's stay as they are
        dirty = bool(went and any(on))                    # the list is for another name now: its choices go along
        total = lambda: sum(len(con.saved(c[1])) for c, o in zip(cheats, on) if o)
        fits = 0 < sum(len(con.saved(c[1])) for c in cheats if c[2]) <= con.max; x_now = lambda: 'off' if any(on) else 'on' if fits else ''
        def step(*s): exp.extend([x_now()] * len(s)); steps.extend(s)
        for _ in range(r.randint(0, 12)):
            if r.random() < .2:                          # all of them, off after a question, on only if they can be on together
                step(X); yes = r.random() < .7; way = r.choice(([UP], [DOWN, DOWN])) + [A] if yes else []; exp.extend([('options', x_now())] * len(way)); steps.extend(way)
                if yes and x_now(): on = [False] * len(on) if any(on) else usable[:]; dirty = True
                else: exp.append(('options', x_now())); steps.append(r.choice((B, X)))
                if r.random() < .3: step(WAIT | r.choice((10, 50, 300)))
                continue
            t = r.randrange(len(cheats)); d = (t - cur) % len(cheats); step(*([DOWN] * d if d <= len(cheats) // 2 else [UP] * (len(cheats) - d)))
            cur = t; step(A)
            if cheats[t][2]:
                on[t] = not on[t]
                if total() > con.max: on[t] = False
                else: dirty = True
            if r.random() < .3: step(WAIT | r.choice((10, 50, 300)))
        step(B)
        before = dict(card); codes = [x for c, o in zip(cheats, on) if o for x in con.saved(c[1])]
        new = dict(want)
        if dirty and went: new.pop(went)
        if dirty: new.pop(key, None); new.update({key: (codes, title[:31], rel(file))} if codes else {})
        disk[file] = data; first = r.random() < .5; card, screens, last, _ = go(card, steps, {}, None, first)
        if first: screens.insert(0, screens[0])          # that pick was before the first page
        got = parse(card.get(path), con); assert got == new, ('file', con.name, key, went, got, codes)
        if not dirty: assert card.get(path) == before.get(path), 'written without a change'
        assert set(card) <= {path, path + '.new', GAMES} and card.get(path) == card.get(path + '.new', card.get(path)), 'another file was made'; assert listed(card) == list(dict.fromkeys(listed(before) + [rel(file)])), 'the picked list is added, once'
        overview(last, card, rel(file)); shot = screens[page]
        assert shot.line[0] == title and (con.id in ('none', 'filename') or not cheats[0][2] or shot.right == code), (shot.line, shot.note)
        for i, c in enumerate(cheats[:SOME if shot.note[0] else FULL]):
            assert shot.line[i + 1] == shown(c[0]) and shot.switch[i + 1] in ((1, 3) if c[2] else (1,)) and (shot.grey >> i + 1 & 1) == (not c[2]), (con.name, shot.line[i + 1], c)
        c, top = 0, 0
        assert len(exp) == len(steps) - page
        for x, t, what in zip(screens[page:], steps[page:], exp):
            if what[:1] == ('options',): assert x.line[0] == 'Options' and x.line[3] == 'Turn All Cheats ' + (what[1] or 'on').title() and x.grey >> 3 & 1 == (not what[1]), (x.line, what); continue
            assert 'X Options   ' in x.bottom, x.bottom
            seen = SOME if x.note[0] else FULL; assert not x.note[0] or not cheats[c][2] or x.note[0] in ('Too many cheats on.', 'List too long: its end is left out.'), x.note
            top = min(top, c); top = max(top, c - seen + 1); top = max(0, min(top, len(cheats) - seen)); long = 14 * seen; first_ = 22; end = first_ + long; size = max(8, long * seen // len(cheats))
            assert [t for t in x.line[1:] if t] == [shown(q[0]) for q in cheats[top:top + seen]], (x.line, top)
            assert x.pill == c - top + 1 and x.line[x.pill] == shown(cheats[c][0])
            assert x.bar == ((min(first_ + long * top // len(cheats), end - size), size) if len(cheats) > seen else (first_, 0)), (x.bar, top, len(cheats))
            if t in (UP, DOWN): c = (c + (1 if t == DOWN else -1)) % len(cheats)
        for s in screens:                                                                 # a long name rests, moves a point every second frame, rests
            over = (small(s.line[s.pill]) - (228 if s.switch[s.pill] else 243) if s.tiny else wide(s.line[s.pill]) - 186) if s.pill < 15 else 0; assert over > 0 or not s.moved
        want = new
        if r.random() < .6:                              # another game of the first page: switched off, kept, or opened
            paths = rows(card, con); m = r.randrange(len(paths)); at = paths.index(rel(file)); d = (m - at) % len(paths); one = paths[m]; is_on = any(v[2] == one for v in want.values())
            what = r.choice('off keep open open'.split() if is_on else ['open', 'nothing']); go_to = opened(file, known, want, code) + [B] + ([DOWN] * d if r.random() < .5 else [UP] * (len(paths) - d))
            card, screens, last, _ = go(card, go_to + {'off': [X, X], 'keep': [X, r.choice((A, B))], 'open': [A], 'nothing': [X]}[what], {file: data})
            x = screens[len(go_to)]; assert x.line[x.pill] == row_title(paths, m) and x.switch[x.pill] == (3 if is_on else 0), x.line
            if what in ('off', 'keep'): assert screens[len(go_to) + 1].bottom == 'X Turn All Off    B Keep'
            if what == 'off': want = {k: v for k, v in want.items() if v[2] != one}
            if what == 'off': overview(last, card, one if one in rows(card, con) else min(m, len(rows(card, con)) - 1))
            elif what in ('keep', 'nothing'): overview(last, card, one)
            elif one == rel(file):
                k = next((k for k, v in want.items() if v[2] == one), None)
                if k: assert last.line[0] == full(want[k]) and last.pill == 1 and (k.split('#')[0] == last.right or not cheats[0][2] or con.id in ('none', 'filename')) and (k != key or last.switch[1:] == [3 if a else 1 for a in found(want[k][0])[:len(last.switch) - 1]] + [0] * (len(last.switch) - 1 - len(on))), (last.line, last.switch, on)
                else: assert last.line[0] == (title if known is not None else 'Which game?'), last.line
            elif is_on or r.random() < .5: assert last.line[0] in (title_at(one), 'Which game?') and last.pill in (1, 15), last.line
            else:                                       # one without cheats that is gone says so when it is opened, and is off the page then
                del disk[DIR + one]; before = listed(card); card, screens, last, _ = go(card, go_to + [A, B], {}); assert screens[-1].line[0] == 'List not found' and screens[-1].bottom == 'B Back' and screens[-1].note[1] == 'If you still have it, pick it again.', screens[-1].line
                assert listed(card) == [p for p in before if p != one], 'a list that is gone'
            if go_to[0] == ('pick', file) and key in want: want = {k: v for k, v in want.items() if k == key or v[2] != rel(file) or k.split('#')[0] != key.split('#')[0]}      # picked again: what was for its old name goes
            assert parse(card.get(path), con) == want, ('the overview', what, is_on, one, file, go_to, parse(card.get(path), con), want)
        if r.random() < .3:                             # the card goes away during a save
            file, data, cheats, known = make_list(r, con, keys[n], titles[n], 'txt'); file = DIR + 'test/' + file; code = keys[n] if keys[n] is not None else known; key = named(code, check_of(data, con)); do = [A, DOWN, A, B, B]
            steps = opened(file, known, want, code) + do
            whole, _, _, _ = go(card, steps, {file: data}); all_ = parse(whole.get(path), con); ok = (want, all_, {})
            lost = 0
            for cut in range(11):
                half, screens, last, _ = go(card, steps, {file: data}, cut); b = half.get(path); new = b and b[:4] == b'\xA5' * 4; done = not new and parse(b, con) == all_
                assert b == card.get(path) or not b or b[:4] == bytes(4) or (new and not card.get(path)) or parse(b, con) in ok, ('cut', cut)
                if screens[-1].note[0].startswith('Not saved'): assert screens[-1].bottom.endswith('B Leave Unsaved') and all((n, w) in zip(screens[-2].line, screens[-2].switch) for n, w in zip(screens[-1].line, screens[-1].switch) if n in screens[-2].line), 'a failed save'
                assert done or screens[-1].note[0].startswith('Not saved'), ('said nothing', cut)
                # started again: the choices from before the save or the new ones, never fewer
                again, _, _, _ = go(half, [0], {file: data}); state = parse(again.get(path), con); assert state in (want, all_), ('lost by a cut', cut); lost += state == all_ and not done
                if state == all_: continue
                again, _, _, _ = go(again, opened(file, known, state, code) + do, {file: data}); assert parse(again.get(path), con).get(key) == all_.get(key), 'after a cut'
            assert lost or want == all_ or not all_, ('nothing was taken from the spare file', want, all_)
    return True


def reading(lib):                                     # the page while the card is read, of a program that stays there for a button: its text is in the middle
    _, s, _, _ = run(lib, {}, [A], {}); assert [x.strip(font.GAP + ' ') for x in s[0].line] == ['', '', '', '', 'Reading...', '', ''] and not s[0].bottom, s[0].line
    rows = [sum(v << 32 * (8 - k) for k, v in enumerate(struct.unpack('<9I', s[0].points[36 * y:36 * y + 36]))) for y in range(240)]; ys = [y for y, v in enumerate(rows) if v]; every = 0
    for v in rows: every |= v
    left, right = BITS - every.bit_length(), BITS - (every & -every).bit_length(); assert ys[0] + ys[-1] == 239 and abs(left + right - 266) <= 2, ('not in the middle', ys[0], ys[-1], left, right)
    assert s[0].grey >> 3 & 3 == 3, 'grey'


def trouble(lib):
    con = PLAYSTATION; path = con.file; text = {f'{c}.txt': f'[SLUS_000.0{i}]\n{c}\n80012344 0001\n'.encode() for i, c in enumerate('abd')}; one = {**text, 'c': con.text}
    paths = b''.join(b'test/%c.txt\n' % c for c in b'abd'); steps = [('pick', 'a.txt'), A, B, DOWN, A, A, B]; none = lambda k, kind, name: (0, 0); go = lambda s, card, t: run(lib, card, s, one, None, 'c', False, False, t)
    good, _, end, _ = go(steps, {GAMES: paths}, none); assert len(parse(good[path])) == 2 and good[GAMES] == paths and end.line[1:4] == ['a', 'b', 'd']
    same = lambda r: r[0] == good and r[2].line == end.line and r[2].switch == end.switch
    for frames in (100, 700, 2500):                                        # slow: only waits
        for m in (1, 7): assert same(go(steps, {GAMES: paths}, lambda k, kind, name: (frames * (k % m == 0), 0))), ('slow', frames, m)
    for e in (1, 2, 5, 7):                                                 # every third to fifth command goes wrong once
        for m in (3, 4, 5): assert same(go(steps, {GAMES: paths}, lambda k, kind, name: (0, (e if kind != OPEN or e > 2 else 5) * (k % m == 0)))), ('for a moment', e, m)
    for m in (4, 5, 7): assert same(go(steps, {GAMES: paths}, lambda k, kind, name: (0, 15 * (kind == READ and name != None and not name.endswith('.txt') and k % m == 0)))), ('closed', m)
    six = {f'{i} gpqy.txt': text['a.txt'] for i in range(7)}; run(lib, {GAMES: b''.join(b'test/%s\n' % n.encode() for n in six)}, [0, A] + [DOWN] * 5 + [A, B], {**six, 'c': con.text}, None, 'c', False, False, lambda k, kind, name: (300, 0))
    start = {GAMES: paths, path: good[path]}
    for kind, name in ((READ, GAMES), (OPEN, GAMES), (READ, path), (OPEN, path), (READ, DIR + 'test.system'), (OPEN, DIR + 'test.system')):      # for good: nothing on the card changes, and A tries again
        bad = lambda k, x, n: (0, 5 * (x == kind and n == name and (k < 40 if again else 1)))
        again = 0; card, s, last, _ = go([('pick', 'a.txt'), 0, B, A], start, bad); assert card == start and last.line[0] == 'SD card error' and name.split('/')[-1].replace('test.', 'test.') in last.note[0] and last.note[1] == 'Nothing on the card was changed.' and last.line[1:] == page_of('1. Start Cheat Manager again.', '2. Still there? Check the SD card on a PC.'), (kind, name, last.line, last.note)
        assert last.bottom.startswith('A Try Again')
        again = 1; card, _, last, _ = go([('pick', 'a.txt')] + [B] + [A] * 7, start, bad); assert card[GAMES] == paths and last.line[0] != 'SD card error', (kind, name, last.line)
    for at in range(2, 16): card, s, last, _ = go([0], start, lambda k, kind, n: (0, 3 * (kind == OPEN and k >= at))); assert card == start, 'a card pulled out took cheats away'
    out = []                                                               # out for a moment, from the first list on, and back for the save
    def away(k, kind, n): out.extend([k] * (kind == OPEN and (len(out) == 1 or not out and n != GAMES and n.endswith('.txt')))); return 0, 3 * (k in out)
    card, s, last, _ = go([0], start, away); assert card == start, 'a card pulled out for a moment took cheats away'
    card, s, last, _ = go([UP, A, A], start, lambda k, kind, n: (0, 5 * (kind == OPEN and str(n).endswith('.txt') and n != GAMES))); assert last.line[0] == 'SD card error' and last.note[0].startswith("This list couldn't be read") and card == start, last.line


def switches(data):
    """Of a libretro .cht, read on its own: (where the = of each cheat's enable line is, where its value ends, on)."""
    return {int(m[1]): (m.start(2), m.end(3), m[3].strip(b' "')[:1] in (b't', b'T', b'1')) for m in re.finditer(rb'^cheat(\d+)_enable\s*(= *)("?\w+"?)', data, re.M)}


def presses(lib, seed):
    """Buttons pressed at any time, on a card that is slow and a page that takes time to draw. Every press counts once, on the page it was made on, or not at all when that page
    had already been left; what is left is gone from the screen at once; and in a list up and down work while a save goes on."""
    r = random.Random(seed); con = CONSOLES[2]; names = lambda k, n: ''.join(f'{k} {i}{" and a name that is longer than its line, so that it moves" * (i % 5 == 2)}\n0200{i:04X} 00000001\n' for i in range(n)).encode()
    lists = {f'{DIR}ds/{n} [{c}].cht': names(n[0], k) for n, c, k in (('Alpha', 'AAAA', 33), ('Beta', 'BBBB', 5), ('Gamma', 'CCCC', 15))} | {DIR + 'ds.system': con.text, DIR + 'ds/Delta.cht': names('D', 4), DIR + 'ds/Empty [EEEE].cht': b'nothing\n'}
    own = {f'{DIR}gbc/{n}.cht': ''.join(f'cheat{i}_desc = "{n[0]} {i}"\ncheat{i}_code = "0{i}"\ncheat{i}_enable = false\n' for i in range(k)).encode() for n, k in (('One', 20), ('Two', 3))}
    card = own | {GAMES: b'ds/Alpha [AAAA].cht\nds/Beta [BBBB].cht|+\nds/Gamma [CCCC].cht\nds/Delta.cht\nds/Empty [EEEE].cht\ngbc/|Game Boy Color\ngbc/One.cht|-GBC\ngbc/Two.cht|-GBC\n', COPIES: b'ds/Beta [BBBB].cht\n+Beta one\n+Beta two\n+Beta three\n'}
    row, slow = r.choice((20, 100, 300)), r.choice((0, 3000, 30000, 120000)); at, plan = 3_000_000, []
    if seed % 3: plan += [(at + 1_400_000 * i, at + 1_400_000 * i + 80_000, k) for i, k in enumerate([A, r.choice((DOWN, UP, A)), A])]; at += 4_200_000 + 16 * slow
    if seed % 8 == 5:       # on the page of games, X and at once X again: the second is no answer to a question that nobody has seen yet; and a button right after the answer is none for the page that isn't back yet
        row, slow, at, plan = r.choice((300, 600, 1000)), 0, 3_000_000, []
        for k, gap in ((A, 1500), (A, 1500), (A, 3000), (B, 3000), *(((X, r.randint(5, 60)), (X, 2500)) if r.random() < .3 else ((X, 2500), (r.choice((B, DOWN)), r.randint(5, 60)), (r.choice((B, X, DOWN)), 2500)))): plan.append((at, at + 3_000, k)); at += gap * 1000
    if seed % 8 == 6:       # into the search and out of it, with a press at once behind that: it is for neither page
        row, slow, at, plan = r.choice((300, 600)), 0, 3_000_000, []; out = r.random() < .5
        for k, gap in ((A, 1500), (A, 1500), (Y, 2500 if out else r.randint(5, 60)), *([(B, r.randint(5, 60))] if out else []), (r.choice((A, DOWN)), 2500)): plan.append((at, at + 3_000, k)); at += gap * 1000
    for _ in range(r.randint(8, 40)):
        hold = r.choice((r.randint(30, 190), r.randint(30, 190), 6)) * 1000; plan.append((at, at + hold, r.choices((DOWN, UP, A, B, X, LEFT, RIGHT, Y), (9, 4, 5, 4, 3, 1, 1, 2 * (seed % 2)))[0])); at += hold + r.choice((3, 25, 60, 120, 300, 900, 1500)) * 1000
    plan.append((at + 9_000_000, at + 9_100_000, DOWN))         # the answer to a question that is still there, so that all is saved
    out, (done, seen), last, _ = run(lib, card, [], lists, None, None, False, False, None, None, None, (plan, row, slow))
    kind = lambda title, bottom: ('typing' if title and 'A Type' in bottom else title, 'Keep' in bottom, bottom == '', 'A Open' in bottom, 'A Type' in bottom); on = lambda t: next((kind(*x[1:3]) for x in reversed(seen) if x[0] <= t), None)
    assert all(bool(took) != bool(gone) for _, _, _, took, gone in done), 'a press neither counted nor forgotten'
    took = [x for x in done if x[3]]; same, s, end, _ = run(lib, card, [WAIT | 1] + [x[2] for x in took] + [WAIT | 60, 0], lists)
    assert (last.line, last.switch, last.pill) == (end.line, end.switch, end.pill), ('not one step a press', last.line[0], last.pill, end.line[0], end.pill, seed)
    assert {k: v for k, v in out.items() if k[-4:] == '.cht' or k == GAMES} == {k: v for k, v in same.items() if k[-4:] == '.cht' or k == GAMES} and parse(out.get(con.file), con) == parse(same.get(con.file), con), ('not saved', seed)
    page = lambda x: kind(x.line[0], x.bottom); before = 0
    for x, y, z in zip(took, s[1:], s[2:]):
        assert on(x[0]) == page(y), ('counted on another page than it was made on', on(x[0]), page(y), seed)
        if page(y) != page(z): new = next(t for t, *what in seen if t > x[3] and kind(*what[:2]) != page(y)); assert new - x[3] <= 330 * row + 60_000, ('no answer to a button for', new - x[3], page(y), page(z), row, slow, seed)
        if x[2] & 15 and before < x[0] and page(y) == page(z): assert x[3] - x[0] <= 250 * row + 60_000, ('waits', x[3] - x[0], page(y), row, slow, seed)
        before = x[3]
    for x in done:
        if x[4]: new = next(kind(*w[1:3]) for w in reversed(seen) if w[0] <= x[4] + 50); assert new not in (on(x[0]), on(x[0] - 300)) or on(x[0]) != on(x[0] - 300), ('forgotten on its own page', on(x[0]), new, seed)
    if seed: return
    # held: one step, after a third of a second fifteen a second; the time in which a page is drawn is no part of that
    for hold, row, least, most in ((300, 20, 1, 1), (450, 12000, 1, 1), (1000, 20, 10, 12), (1000, 300, 5, 12)):
        _, _, last, _ = run(lib, card, [], lists, None, None, False, False, None, None, None, ([(30_000_000, 30_080_000, A), (60_000_000, 60_080_000, A), (99_000_000, 99_000_000 + hold * 1000, DOWN)], row, 0)); n = int(last.line[last.pill].split()[1]); assert least <= n <= most, ('held', hold, row, n)


def in_place(lib, rounds):
    """A console without a console file: the switches are in the lists themselves."""
    for seed in range(rounds):
        r = random.Random(seed); eol = r.choice((b'\n', b'\r\n')); names, want, card, marks = [f'Hand/Game {i}.cht' for i in range(3)], {}, {}, {}
        for n in names:
            out, w = r.choice((b'', b'; a remark = 1' + eol)) + b'cheats = 9' + eol, []; no = r.choice((0, 0, 5))
            for i in range(r.randint(1, r.choice((4, 25)))):
                kind = r.choice('cccccchn'); state = r.random() < .3; name = r.choice(('Lives', 'All items, ' + 'y' * 60, 'x = 1', '99% "')).split('"')[0] + f' {no + i}'
                v = r.choice((b' = true', b'=true', b' = "true"', b' = 1', b' =   true', b' = TRUE') if state else (b' = false', b'=false', b' = "false"', b' = 0', b' =  false'))
                lines = [b'_desc = "' + name.encode() + b'"', b'_code = "' + (b'' if kind == 'h' else bytes(r.choice(b'0123456789ABCDEFX+-:') for _ in range(r.choice((8, 17, 400))))) + b'"'] + ([b'_enable' + v + r.choice((b'', b' ', b'   # on?'))] if kind != 'n' else [])
                if kind == 'c' and r.random() < .3: r.shuffle(lines)
                out += eol.join(b'cheat%d' % (no + i) + l for l in lines) + eol * r.choice((1, 2))
                if kind != 'h': w.append((no + i, kind == 'c', state and kind == 'c'))
            if not w: out += b'cheat99_desc = "Z"' + eol + b'cheat99_code = "1"' + eol + b'cheat99_enable = false'; w = [(99, True, False)]
            card[DIR + n], want[n], marks[n] = out, w, r.choice('*-')
        others = 'test/a.cht\n' if r.random() < .5 else ''; card[GAMES] = ('; made by the plugin\n' + others + ''.join(f'{n}|{marks[n]}HAN\n' for n in names[:2])).encode(); start = dict(card)
        for turn in range(4):
            n = r.choice(names[:2] if turn else names); w = want[n]; at = 0; on = [x[2] for x in w]; can = [x[1] for x in w]; steps = [('pick', DIR + n)]
            for _ in range(r.randint(0, 7)):
                k = r.random()
                if k < .8: i = r.randrange(len(w)); steps += [DOWN] * ((i - at) % len(w)) + [A] + [WAIT | 60] * r.randint(0, 1); at = i; on[i] ^= can[i]
                elif any(on): steps += ALL; on = [False] * len(on)
                elif sum(can) <= 32 and any(can): steps += ALL; on = list(can)
            before = dict(card); card, s, last, _ = run(lib, card, steps + [WAIT | 60, 0, B], {}); want[n] = [(a, b, c) for (a, b, _), c in zip(w, on)]
            now, old = card[DIR + n], before[DIR + n]; assert len(now) == len(old); got = switches(now)
            assert [got[a][2] if b else False for a, b, _ in w] == on, ('in place', seed, turn, on, now)
            left = bytearray(now)
            for a, (x, y, _) in switches(old).items(): left[x:y] = old[x:y]
            assert bytes(left) == old, ('in place: something else in the list changed', seed)
            assert all(card[k] == before[k] for k in card if k not in (DIR + n, GAMES)) and set(card) == set(before), 'in place: another file'
            assert f'{n}|{"*" if any(on) else "-"}' in card[GAMES].decode(), ('in place: the mark', seed, turn, card[GAMES])
            x = s[-1]; assert x.line[0] == n[5:-4] and x.switch[x.pill] == (3 if on[at] else 1) and (len(x.line[x.pill]) > 60 or x.line[x.pill].endswith(f' {w[at][0]}') or w[at][0] == 99), (x.line[x.pill], x.switch[x.pill], at, w[at])
    # the page of games shows the marks and the tag, and turns a list off
    one = b'cheat0_desc = "A"\ncheat0_code = "1"\ncheat0_enable = true\ncheat1_desc = "B"\ncheat1_code = "2"\ncheat1_enable = false\n'; a, b = DIR + 'Hand/A.cht', DIR + 'Hand/B.cht'; g = b'Hand/A.cht|*HAN\nHand/B.cht|-HAN\n'; card = {a: one, b: one.replace(b'true', b'0'), GAMES: g}
    out, s, last, _ = run(lib, card, [0, A, X, B, X, X, 0], {}); assert s[1].side[:2] == ['HAN', ''] and s[1].line[1] == 'Hand' and s[2].line[:3] == ['Hand', 'A', 'B'] and s[2].switch[1:3] == [3, 0] and s[3].bottom.startswith('X Turn All Off') and last.switch[1] == 0, (s[1].side, s[2].switch, last.switch)
    assert out == {**card, a: one.replace(b'= true', b'=false'), GAMES: g.replace(b'*', b'-')}, out
    # no on/off line: said, not switched
    n = one.replace(b'cheat1_enable = false\n', b''); out, s, last, _ = run(lib, {a: n}, [('pick', a), DOWN, A, WAIT | 60, 0], {}); assert last.note == ["This list can't switch this cheat yet. In Pocket Sync or", 'pupdate, run the plugin "Update Cheat Files".'] and out == {a: n}, last.note
    # another list under the same name meanwhile, or the card fails: said, and nothing is written over it
    for data in (one[8:], b'x' * 20, b'x' * 4):         # the same after a save, when the place that was read before is still in the program's memory
        out, _, last, _ = run(lib, {a: one}, [('pick', a), DOWN, A, WAIT | 60, ('put', a, data), A, WAIT | 60, 0], {}); assert last.note == ['Not saved: this list has changed.', 'Open it again.'] and out[a] == data, (last.note, data)
    for data in (one[8:], b'x' * 20, b'; more\n' + one, one + b'\n' * 3 + one): out, _, last, _ = run(lib, {a: one}, [('pick', a), 0, ('put', a, data), DOWN, A, WAIT | 60, 0], {}); same = data.startswith(one); assert same and last.right == 'Saved.' or last.note == ['Not saved: this list has changed.', 'Open it again.'] and last.red == 1 and last.bottom.endswith('B Back') and last.switch[2] == 1 and out[a] == data, (last.note, out[a])
    AGAIN = 'Try again. If it stays, check the card on a PC.'
    for kind, step, e, say, then in ((OPEN, 'open', 5, 'the SD card gave an error', AGAIN), (READ, 'read', 2, 'the SD card gave an error', AGAIN), (WRITE, 'write', 5, 'the SD card gave an error', AGAIN), (OPEN, 'open', 4, 'the Pocket refuses its name or place', 'Run the plugin "Update Cheat Files".'), (OPEN, None, 3, 'this list is no longer there.', 'Pick it again with Load Cheat File.')):
        first = [0]
        def stop(k, what, n): first[0] += what == kind and n == a; return 0, e * (what == kind and n == a and first[0] > {OPEN: 0, READ: 2, WRITE: 0}[kind])
        out, s, last, _ = run(lib, {a: one, GAMES: b'Hand/A.cht|-HAN\n'}, [('pick', a), DOWN, A, WAIT | 60, A, WAIT | 60, B, 0], {}, None, None, False, False, stop)
        for x in (s[4], s[6]): assert x.note == [f'Not saved: {say}' + f' ({step} {e}).' * (step != None), then] and x.red == 1 and out[a] == one and x.switch[1:3] == [3, 1] and x.bottom.endswith('B Back'), (step, x.note, x.switch)
        assert last.line[:2] == ['Hand', 'A'], last.line      # B leaves: nothing waits to be saved
    out, s, last, _ = run(lib, {a: one}, [('pick', a), A, WAIT | 60, 0], {}, None, None, False, False, lambda k, what, n: (0, 5 * (what == WRITE and n == a))); assert last.switch[1] == 3 and last.note[0] and last.bottom == 'A Turn Off   X Options   Y Search   B Back', last.bottom
    for n, x in ((32, 0), (33, 1)): t = b''.join(b'cheat%d_code = "1"\ncheat%d_enable = 0\n' % (i, i) for i in range(n)); _, s, _, _ = run(lib, {a: t}, [('pick', a), X, 0], {}); assert s[-1].line[3] == 'Turn All Cheats On' and s[-1].grey >> 3 == x, (n, s[-1].grey)
    t = b'cheat0_desc = "One"\ncheat0_code = "1"\ncheat0_enable = false\n'; _, s, last, _ = run(lib, {a: t}, [('pick', a), A, WAIT | 60, X, 0], {}, None, None, False, False, lambda k, what, n: (0, 5 * (what == WRITE and n == a))); assert s[3].note[0].startswith('Not saved') and s[3].switch[1] == 1 and last.line[3] == 'Turn All Cheats On', ('the options after a save that failed', last.line)
    # a write that stops after each number of characters: that switch is off here, however it reads, and can be switched; the page shows what is in the file
    for v, on in ((b' = false', 0), (b' = true', 1), (b' = "false"', 0), (b' = "true"', 1), (b' = 0', 0), (b' = 1', 1), (b'=TRUE', 1), (b' =  true', 1)):
        t = one.replace(b' = false', v); at, end, _ = switches(t)[1]; new = switches(run(lib, {a: t}, [('pick', a), DOWN, A, WAIT | 60, 0], {})[0][a]); full = run(lib, {a: t}, [('pick', a), DOWN, A, WAIT | 60, 0], {})[0][a]; assert new[1][2] == (not on), (v, full)
        for n in range(end - at + 1):
            half = t[:at + n] + full[at + n:]; half = full[:at + n] + t[at + n:]; now = half[at + 1:end].strip(b' "').lower(); is_on = now in (b'true', b'1')
            first = [0]
            def cutting(k, what, name):      # the write that turns the switch stops there, and says so or not
                if what == WRITE and name == a and not first[0]: first[0] = 1; card_[0][a][at:at + n] = full[at:at + n]; return 0, 5
                return 0, 5 * (what == WRITE and name == a and first[0] == 1)
            for quiet in (0, 1):
                first[0] = 0; card_ = [None]; out, s, last, _ = run(lib, {a: t}, [('pick', a), DOWN, A, WAIT | 60, 0], {}, None, None, False, False, None if quiet else cutting, card_, half if quiet else None)
                assert out[a] == half and s[-1].switch[2] == (3 if is_on else 1), ('half a write', v, n, quiet, out[a][at:end], s[-1].switch)
                if half == full: assert s[-1].right == 'Saved.' and not s[-1].note[0], (v, n, s[-1].note)
                else: assert s[-1].note == [('Not saved: the SD card saved it wrong (write 10).' if quiet else 'Not saved: the SD card gave an error (write 5).'), AGAIN], (v, n, s[-1].note)
            _, s, _, _ = run(lib, {a: half}, [('pick', a), 0], {}); assert s[-1].switch[2] == (3 if is_on else 1), ('half a switch', half[at:end], s[-1].switch)
            out, s, _, _ = run(lib, {a: half}, [('pick', a), DOWN, A, WAIT | 60, 0], {}); assert switches(out[a])[1][2] == (not is_on) and len(out[a]) == len(t) and out[a][:at] == t[:at] and out[a][end:] == t[end:] and s[-1].switch[2] == (1 if is_on else 3), ('half a switch, switched', half[at:end], out[a][at:end])
            out, s, _, _ = run(lib, {a: half}, [('pick', a), A, WAIT | 60, 0], {}); assert out[a][at + 1:end].strip() in ((b'true', b'1') if is_on else (b'false', b'0')) or now in (b'true', b'1', b'false', b'0'), ('half a switch, repaired with the next save', half[at:end], out[a][at:end])
    # the write is good, only the check of it isn't: the page shows what was written
    first = [0]
    def check(k, what, n): first[0] |= what == WRITE and n == a; return 0, 5 * (what == READ and n == a and first[0])
    out, s, _, _ = run(lib, {a: one}, [('pick', a), DOWN, A, WAIT | 60, 0], {}, None, None, False, False, check); assert switches(out[a])[1][2] and s[-1].switch[2] == 3 and s[-1].note == ['Not saved: the SD card gave an error (check 5).', AGAIN], (s[-1].note, s[-1].switch)
    off = one.replace(b'true', b'false'); first[0] = 0; out, s, _, _ = run(lib, {a: off, GAMES: b'Hand/A.cht|-HAN\n'}, [('pick', a), DOWN, A, WAIT | 60, 0], {}, None, None, False, False, check); assert out[GAMES] == b'Hand/A.cht|*HAN\n' and s[-1].note == ['Not saved: the SD card gave an error (check 5).', AGAIN], (s[-1].note, out[GAMES])      # the mark is written after it: the step named stays the one that failed
    # picked outside the Cheats folder, at its top, or what was picked can't be had
    for p, line in (('/Assets/gbc/common/Game.cht', ["This file isn't in Assets/cheats/common/<platform>,", "so its cheats can't be changed here."]), ('/Assets/cheatmanager/common/Hand/A.cht', ["This file isn't in Assets/cheats/common/<platform>,", "so its cheats can't be changed here."]), (DIR + 'Loose.cht', ["This list isn't in the folder of a platform, like", 'Assets/cheats/common/playstation.'])):
        out, _, last, _ = run(lib, {}, [('pick', p), A], {p: one}); assert last.line[0] == 'Wrong folder' and last.note == line and last.red == 1 and fixes(last) and not out, (p, last.line, last.note)
    out, _, last, _ = run(lib, {a: one}, [('pick', a), 0], {}, None, None, False, False, lambda k, what, n: (0, 2 * (what == GETFILE))); assert last.line[0] == 'SD card error' and last.note[0] == "This file couldn't be read (error 2).", (last.line, last.note)
    # a name the Pocket refuses
    for bad in (a, DIR + 'Hand.system'):
        out, _, last, _ = run(lib, {a: one, GAMES: b'Hand/A.cht|-HAN\n'}, [0, A, A, 0], {}, None, None, False, False, lambda k, what, n: (0, 4 * (what == OPEN and n == bad))); assert bad != a or last.line[0] == "Can't open this file" and last.note == ['This list is refused by the Pocket (error 4).', 'Nothing on the card was changed.'] and fixes(last), (last.line, last.note)
    # more cheats than fit: the end stays as it is
    many = b''.join(b'cheat%d_desc = "%d"\ncheat%d_code = "1"\ncheat%d_enable = true\n' % (i, i, i, i) for i in range(2500)); out, s, last, _ = run(lib, {a: many}, [('pick', a), UP, A, WAIT | 60, 0], {}); got = switches(out[a]); assert s[1].note[0] == 'List too long: its end is left out.' and [i for i in got if not got[i][2]] == [2399], s[1].note
    # a new pick goes into games.txt with its mark
    out, _, _, _ = run(lib, {a: one}, [('pick', a), B, 0], {}); assert out[GAMES].strip() == b'Hand/A.cht|*' and out[a] == one, out[GAMES]
    out, _, _, _ = run(lib, {a: one}, [('pick', a), A, B, 0], {}); assert out[GAMES].strip() == b'Hand/A.cht|-', out[GAMES]


def foreign(lib):
    con = PLAYSTATION; path = con.file; one = {'SLUS-00594.txt': b'Money\n80012344 0001\n', 'c': con.text}; good = [(0x80012344, 1)]; pick = ('pick', 'SLUS-00594.txt'); alone = lambda c: parse(c[path])['SLUS_005.94'][0]
    ours = struct.pack('<4s4s6I', b'CHT1', b'PS1\0', 32, 1, 104, 0, 0, 0) + struct.pack('<16s4I', b'SLUS_005.94', 96, 1, 0x80012345, 64) + b'SLUS-00594'.ljust(32, b'\0') + struct.pack('<II', *good[0])
    assert parse(ours) == {'SLUS_005.94': (good, 'SLUS-00594', '')}
    # a file of the versions before, without the list's path: kept, and it can't be opened again before the list was picked
    _, s, last, _ = run(lib, {path: ours}, [pick, B, DOWN, A, B], one, None, 'c'); assert s[1].switch[1] == 3 and s[4].line[0] == 'List not found' and last.line[:3] == ['PlayStation', 'SLUS-00594', 'SLUS-00594'] and last.switch[1:3] == [0, 3] and last.pill == 2
    card, _, last, _ = run(lib, {path: ours}, [('pick', 'b.txt'), A, B], {'b.txt': b'[SLUS_000.01]\nA\n80000000 0001\n', 'c': con.text}, None, 'c'); assert parse(card[path]) == {'SLUS_005.94': (good, 'SLUS-00594', ''), 'SLUS_000.01': ([(1 << 31, 1)], 'b', 'test/b.txt')}
    def w(at, v): return ours[:at] + struct.pack('<I', v) + ours[at + 4:]
    bad = [b'hello world, this is a text file' * 4, ours[:4] + b'NDS\0' + ours[8:], w(8, 36), w(12, 9), w(16, 1 << 20), w(48, 0x7FFFFFFC), w(52, 0x20000001), w(60, 0x7FFFFFFC), ours[:70]]
    for i, b in enumerate(bad):
        card, _, last, _ = run(lib, {path: b}, [pick, A, B, X, X], one, None, 'c')
        assert card[path] == b and fixes(last) and last.line[0] == "Can't save cheats" and last.note[0].startswith('PlayStation.bin is damaged'), f'foreign file {i} overwritten'
    # a spare file never replaces one that isn't ours; a stopped one is finished from it, but not while the spare can't be read
    card, _, last, _ = run(lib, {path: bad[0], path + '.new': ours}, [pick, B], one, None, 'c'); assert card[path] == bad[0] and last.note[0].startswith('PlayStation.bin is damaged'), 'a foreign file replaced by the spare'
    gone = bytes(32) + ours[32:]; card, _, _, _ = run(lib, {path: gone, path + '.new': ours, GAMES: b'test/SLUS-00594.txt\n'}, [0], one, None, 'c'); assert card[path] == ours, 'not finished'
    card, _, last, _ = run(lib, {path: gone, path + '.new': ours, GAMES: b'test/SLUS-00594.txt\n'}, [0], one, None, 'c', False, False, lambda k, kind, n: (0, 2 * (kind == READ and (n or '').endswith('.new')))); assert card[path] == gone and last.line[0] == 'SD card error', ('spare not read', last.line)
    for t in (b'', b'ab', b'abc', b'Only names\nhere\n', b'\n' * 9, b'80012344', b'cheat0_desc = "x"', bytes(range(256)) * 9):
        card, _, last, _ = run(lib, {}, [('pick', 'a.txt'), A, A, A, B], {'a.txt': t, 'c': con.text}, None, 'c'); assert fixes(last) and last.line[0] == 'No cheats found' and last.note == ['This file has no cheats for PlayStation.', 'See HOW-TO-ADD-CHEATS.txt on the SD card.'] and not last.bottom and not card, (t[:9], last.line)
    # the widest name still moves to its end
    _, s, last, _ = run(lib, {}, [('pick', 'a.txt'), WAIT | 90 + 2 * 1302, 0], {'a.txt': b'[SLUS_005.94]\n' + b'W' * 255 + b'\n80012344 0001\n', 'c': con.text}, None, 'c'); assert last.moved == small('W' * 255) - 228 == 1302, last.moved
    # a card where the file can't be made: said so, with the step, and the choice stays; B asks once, then leaves
    card, s, last, _ = run(lib, {}, [pick, A, B, WAIT | 200, A, A, WAIT | 60, B], one, None, 'c', False, True); assert not card and last.line[:2] == ['PlayStation', 'SLUS-00594']
    for x in (s[3], s[4], s[7]): assert x.note == ['Not saved: the SD card may be full (create 8).', 'Make room on it, then try again.'] and x.switch[1] == 3 and x.bottom == 'A Turn Off   X Options   B Leave Unsaved', (x.note, x.bottom)
    assert s[5].note[0] == '' and s[5].bottom == 'A Turn On   X Options   Y Search   B Back'
    card, _, _, _ = run(lib, {}, [pick, A, B], one, None, 'c'); _, s, last, _ = run(lib, card, [0, A, X, X, 0], one, None, 'c', False, False, lambda k, kind, n: (0, 2 * (kind == WRITE))); assert last.note[0].startswith('Not saved: ') and last.note[1] == 'Try again. If it stays, check the card on a PC.' and last.red == 1, (last.line, last.note)
    # saved by itself 45 frames after the last change; a button pressed meanwhile counts
    two = {'SLUS-00594.txt': b'Money\n80012344 0001\nLives\n80012348 0002\n', 'c': con.text}
    card, s, last, _ = run(lib, {}, [pick, A, WAIT | 40, 0], two, None, 'c'); assert not card and last.note[0] == ''
    card, s, last, _ = run(lib, {}, [pick, A, WAIT | 45, 0], two, None, 'c'); assert alone(card) == good and s[1].note[0] == '' and last.right == 'Saved.'
    # platforms with names too long for their page: the chosen one moves, the other has ... in the middle
    names = ['Nintendo Entertainment System', 'Turbografx and PC Engine CD']; _, s, last, _ = run(lib, {GAMES: ''.join(f'{n}/a.cht\n' for n in names).encode()}, [0, DOWN, WAIT | 90 + 2 * (wide(names[1]) - 186), 0], {f'{DIR}{n}/a.cht': b'A\n80000000 0001\n' for n in names})
    assert s[1].line[:3] == ['Platforms'] + names and wide(names[0]) > 186 and last.moved == wide(names[1]) - 186 > 0, (s[1].line, last.moved)
    # forty platforms: each with its own short name on the left, the first 32 of them
    many = [f'P{i:02d}' for i in range(40)]; sys_ = con.text.decode(); _, s, last, _ = run(lib, {GAMES: ''.join(f'{n}/a.cht\n' for n in many).encode()}, [0, UP, UP, RIGHT] + [DOWN] * 8 + [0], {f'{DIR}{n}.system': re.sub('(?m)^name .*', f'name = {n}', re.sub('(?m)^tag .*', f'tag = {n}', sys_)).encode() for n in many} | {f'{DIR}{n}/a.cht': b'A\n80000000 0001\n' for n in many})
    for x in s[1:] + [last]: assert x.side == [t if int(t[1:]) < 32 else '' for t in x.line[1:]] and len(x.side) == 6, (x.line, x.side)
    assert last.line[1] == 'P02' and s[2].line[1] == 'P34', (s[2].line, last.line)
    # platforms without a console file: games.txt says what to call the folder. The lines for that are no games, stay when the Cheat Manager writes the file, and don't count without a list
    call = b'gbc/|Game Boy Color\ngb/|Game Boy\nnone/|No Lists\n'; has = call + b'gb/a.cht|*GB\ngbc/b.cht|-GBC\ngbc/c.cht|-GBC\nodd/d.cht|-\n'; one_ = b'cheat0_desc = "A"\ncheat0_code = "1"\ncheat0_enable = false\n'; there = {f'{DIR}{n}.cht': one_ for n in ('gb/a', 'gbc/b', 'gbc/c', 'odd/d', 'new/e', 'gbc/new')} | {DIR + 'gb/a.cht': one_.replace(b'false', b'true')}
    card, s, last, _ = run(lib, {GAMES: has}, [0, DOWN, A, DOWN, B, UP, A, X, B, B, DOWN, DOWN, A], there); assert s[1].line == ['Platforms', 'Game Boy', 'Game Boy Color', 'odd', '', '', ''] and s[1].side == ['GB', 'GBC', '', '', '', ''] and s[3].line[:4] == ['Game Boy Color', 'b', 'c', ''] and s[7].line[:3] == ['Game Boy', 'a', ''] and s[7].switch[1] == 3 and last.line[:3] == ['odd', 'd', ''] and card[GAMES] == has, ([x.line for x in s], card[GAMES])
    _, s, _, _ = run(lib, {GAMES: call}, [0, 0], there); overview_empty(s[1])
    card, s, last, _ = run(lib, {GAMES: has}, [('pick', DIR + 'gbc/new.cht'), B, ('pick', DIR + 'new/e.cht'), B, B], there, None, None, True); assert s[1].line[:4] == ['Game Boy Color', 'b', 'c', 'new'] and last.line == ['Platforms', 'Game Boy', 'Game Boy Color', 'odd', 'new', '', ''] and card[GAMES].rstrip(b'\n') == has + b'gbc/new.cht|-\nnew/e.cht|-', (s[1].line, last.line, card[GAMES])
    card, s, last, _ = run(lib, {GAMES: has}, [('pick', DIR + 'gbc/empty.cht'), 0], {**there, DIR + 'gbc/empty.cht': b'nothing'}); assert last.line[0] == 'No cheats found' and last.note[0] == 'This file has no cheats for Game Boy Color.', (last.line, last.note)
    # the card is slow while the last cheat of the page is the chosen one: the message takes its line, the pill goes and comes back
    many = {'SLUS-00594.txt': b''.join(b'C%d\n800123%02d 0001\n' % (i, i) for i in range(15)), 'c': con.text}
    card, s, last, _ = run(lib, {}, [pick] + [DOWN] * 13 + [A, WAIT | 60, 0], many, None, 'c', False, False, lambda k, kind, n: (200, 0)); assert last.pill == 14 and last.line[14] == 'C13' and last.switch[14] == 3 and last.right == 'Saved.' and any(x.note[0].startswith('The SD card is slow') and x.line[1:] == [f'C{i}' for i in range(SOME)] and x.pill == 15 for x in s), last.line
    _, s, last, _ = run(lib, {}, [pick, RIGHT, UP, LEFT, RIGHT, RIGHT], many, None, 'c'); assert [x.line[x.pill] for x in s[1:] + [last]] == ['C0', 'C14', 'C13', 'C0', 'C14', 'C14'], 'left and right'
    # at once when the Pocket's menu opens, the way to quit; without a change nothing is written
    card, s, last, _ = run(lib, {}, [pick, A, ('menu', 1), 0], two, None, 'c'); assert parse(card.get(path)) and alone(card) == good and last.right == 'Saved.', 'not saved in the menu'
    card, s, last, _ = run(lib, {}, [pick, ('menu', 1), WAIT | 99, 0], two, None, 'c'); assert not card
    card, s, last, _ = run(lib, {}, [pick, A, WAIT | 45, ('busy', DOWN), A, WAIT | 99, A, WAIT | 45, UP, A, WAIT | 45], two, None, 'c')
    assert s[3].right == 'Saving...' and s[4].pill == 2 and s[5].switch[1:3] == [3, 3] and s[6].right == 'Saved.' and last.right == 'Saved.' and not parse(card[path]), ([(x.pill, x.switch[1:3]) for x in s + [last]], last.note, card)
    # another list from the Pocket's menu while the first is open: its changes are saved, the other one opens
    more = {**two, 'b.txt': b'[SLUS_000.01]\nA\n80000000 0001\n', 'z.txt': b'Z\n80000000 0001\n'}
    card, s, last, _ = run(lib, {}, [pick, A, ('pick', 'b.txt'), A, ('pick', 'z.txt'), ('pick', 'b.txt'), B], more, None, 'c'); assert set(parse(card[path])) == {'SLUS_005.94', 'SLUS_000.01'} and s[3].line[:2] == ['b', 'A'] and s[5].line[0] == 'Which game?' and s[6].switch[1] == 3 and last.line[:4] == ['PlayStation', 'SLUS-00594', 'b', 'z'] and last.pill == 2 and last.switch[1:3] == [3, 3], last.line
    # both open from the first page, and stay there with nothing on
    card, s, last, _ = run(lib, card, [('pick', 'b.txt'), B, UP, A, DOWN, A, B, DOWN, A, A, B, UP, X, X, X, A], more, None, 'c')
    assert s[4].line[:3] == ['SLUS-00594', 'Money', 'Lives'] and s[4].switch[1:3] == [3, 1] and s[7].line[1:3] == ['SLUS-00594', 'b'] and s[7].pill == 1 and s[9].line[0] == 'b' and s[11].switch[1:3] == [3, 0] and s[11].pill == 2 and s[11].bottom == 'A Open    B Back' and s[13].bottom.startswith('X Turn') and s[14].bottom == 'A Open    B Back', [(x.line, x.pill) for x in s]
    assert last.line[1] == 'Money' and last.switch[1] == 1 and not parse(card[path])
    # a game's code is asked once: its list is known by its path as long as it has cheats on
    z = [('pick', 'z.txt'), B]; card, s, last, _ = run(lib, {}, z, more, None, 'c'); assert s[1].line[0] == 'Which game?' and s[1].line[6] == 'z' and s[1].line[3] == 'SLUS_000.00' and s[1].note[1] == 'SLUS-00603 is entered as SLUS_006.03.' and s[1].bottom and last.line[:2] == ['PlayStation', 'z'] and last.switch[1] == 0
    card, s, last, _ = run(lib, {}, [('pick', 'z.txt')] + enter(con, 'SLES_123.45') + [A, B], more, None, 'c'); card, s, last, _ = run(lib, card, z[:1], more, None, 'c'); assert last.switch[1] == 3 and last.right == 'SLES_123.45'
    # opened from the overview it stays the game it was saved for, also when the list names another one by now
    _, s, last, _ = run(lib, card, [pick, B, UP, A], {**more, 'z.txt': b'[SLUS_000.09]\nZ\n80000000 0001\n'}, None, 'c'); assert last.switch[1] == 3 and last.right == 'SLES_123.45', last.note
    # the switches: one on, one off, two the core can't run, for their own reasons; the chosen one is on the pill
    _, s, last, _ = run(lib, {}, [('pick', 'a.txt'), A, DOWN, DOWN, A, DOWN], {'a.txt': b'[SLUS_005.94]\nOne\n80012344 0001\nTwo\n80012348 0001\nNo\nC2012348 0001\nFill\n80012348 ????\n', 'c': con.text}, None, 'c'); x = s[5]; assert x.switch[:7] == [0, 3, 1, 1, 1, 0, 0] and x.pill == 3 and x.grey == 1 << 0 | 1 << 3 | 1 << 4 and x.bottom == 'X Options   Y Search   B Back', (x.switch, x.grey)
    assert x.note == ["This cheat can't be used:", "this core doesn't support this type of code."] and last.note == ['This cheat has a ? in its code.', 'Put a value there on a computer.']
    assert (s[1].switch[1], s[1].pill, s[2].switch[1], s[2].pill) == (1, 1, 3, 1)
    for y in (s[1], s[2], s[3], x): looks(y, 1); looks(y, 2); looks(y, 3)      # on, off and grey, each chosen and not
    # too many codes: the last switch stays off, the others are saved
    _, s, last, _ = run(lib, {}, [pick, A, DOWN, A], {'SLUS-00594.txt': ('A\n' + '80012344 0001\n' * 20 + 'B\n' + '80012344 0001\n' * 11).encode(), 'c': con.text}, None, 'c'); assert last.note == ['Too many cheats on.', 'Turn another off first.'] and last.switch[1:3] == [3, 1] and last.bottom == 'X Options   Y Search   B Back'
    _, s, last, _ = run(lib, {}, [pick, A, DOWN, A, WAIT | 60, UP, A, DOWN, A], {'SLUS-00594.txt': ('A\n' + '80012344 0001\n' * 20 + 'B\n' + '80012344 0001\n' * 11).encode(), 'c': con.text}, None, 'c'); assert s[5].note[0] == 'Too many cheats on.' and s[6].note[0] == '' and s[6].bottom == 'A Turn Off   X Options   Y Search   B Back' and last.switch[1:3] == [1, 3]     # saving leaves the message
    # one cheat that is more than the core holds, also when its line is cut
    _, s, last, _ = run(lib, {}, [pick, A, DOWN, A], {'SLUS-00594.txt': ('A\n' + '80012344 0001\n' * 30 + 'B\n' + '80012344 0001\n' * 31 + 'C\n' + '80012344+0001+' * 90 + '\n').encode(), 'c': con.text}, None, 'c'); assert last.switch[1:4] == [3, 1, 1] and last.grey == 1 << 0 | 1 << 2 | 1 << 3 and last.note == ['This cheat is too long for the core:', 'it has more codes than fit.'] and last.bottom == 'X Options   Y Search   B Back', (last.note, last.grey)
    for n, text, fits in ((15, 'B\n' + '80012344 0001\n' * 15, 1), (15, 'B\n' + '80012344 0001\n' * 16, 0), (0, 'B\nC2012344 0001\n', 0)):      # all on: just fits, one too many, none that can be on
        card, s, last, _ = run(lib, {}, [pick, X, UP, A, WAIT | 60], {'SLUS-00594.txt': (('A\n' + '80012344 0001\n' * n if n else '') + text).encode(), 'c': con.text}, None, 'c'); assert s[2].grey >> 3 == (not fits) and (len(parse(card[path])['SLUS_005.94'][0]) == 30 and s[4].switch[1:3] == [3, 3] if fits else path not in card and last.line[0] == 'Options'), (n, s[2].grey, last.line)
    # a name that ends right before its switch stays whole when only the switch changes
    name = next(n for i in range(20) for h in range(1, 38) for n in ['i' * i + 'H' * h] if 226 <= small(n) <= 228)
    _, s, last, _ = run(lib, {}, [('pick', 'a.txt'), A, DOWN, UP, A], {'a.txt': f'[SLUS_005.94]\n{name}\n80012344 0001\nTwo\n80012348 0001\n'.encode(), 'c': con.text}, None, 'c'); assert (last.line[1], last.switch[1], s[2].switch[1]) == (name, 1, 3)
    # more than fits: the end is left out, what is there is whole
    big = '\n'.join(f'Cheat {i}\n80{i:06X} {i:04X}' for i in range(2600)).encode()
    card, s, last, _ = run(lib, {}, [pick, UP, A, B], {'SLUS-00594.txt': big, 'c': con.text}, None, 'c'); assert alone(card) == [(0x80000000 | 2399, 2399)] and s[1].note[0].startswith('List too long') and s[2].bar == (210, 8), s[2].bar
    many = '\n'.join([f'Cheat\n80{i:06X} {i:04X}' for i in range(1)] + ['Rest'] + [f'80{i:06X} 0001' for i in range(17100)]).encode()
    card, s, last, _ = run(lib, {}, [pick, A, B], {'SLUS-00594.txt': many, 'c': con.text}, None, 'c'); assert alone(card) == [(0x80000000, 0)] and s[1].note[0].startswith('List too long')
    # 2,400 long names: all there, the first ones whole, the last ones 33 letters
    long = '\n'.join(f'{i:04d} ' + 'long name ' * 7 + f'\n80{i:06X} 0001' for i in range(2400)).encode(); _, s, last, _ = run(lib, {}, [pick, UP], {'SLUS-00594.txt': long, 'c': con.text}, None, 'c')
    assert s[1].line[1] == shown('0000 ' + 'long name ' * 7) and last.line[14] == ('2399 ' + 'long name ' * 7)[:33] and not s[1].note[0].startswith('List'), (s[1].line, last.line)
    # few long cheats: as many codes as the names leave room for, to the last byte; the plugin counts the same (plugin/tests/check_plugin.py, Codes)
    tight = lambda n: [(f'c{i:04d}', 30) for i in range(536)] + [('c0536', 15), ('fits it 9', 13)] + [('over', 1), ('and this', 1)][:n]
    for n in (0, 2):
        text = '\n'.join(f'{name}\n' + '\n'.join(f'80{i:06X} {j:04X}' for j in range(k)) for i, (name, k) in enumerate(tight(n))).encode(); card, s, last, _ = run(lib, {}, [pick, UP, A, B], {'SLUS-00594.txt': text, 'c': con.text}, None, 'c')
        assert s[2].line[14:] == ['fits it 9'] and s[1].note[0] == ('List too long: its end is left out.' if n else '') and alone(card) == [(0x80000000 | 537, j) for j in range(13)], (n, s[1].note, s[2].line)
    # the last one has a code too many: it can't be used, its name stays
    text = '\n'.join(f'{name}\n' + '80000001 0001\n' * (k + (k == 13)) for name, k in tight(0)).encode(); _, s, last, _ = run(lib, {}, [pick, UP], {'SLUS-00594.txt': text, 'c': con.text}, None, 'c')
    assert s[1].note[0].startswith('List too long') and last.line[12] == 'fits it 9' and last.note[0] == "This cheat can't be used:", (last.line, last.note)
    # code lines of any length, also when a code or the quote is where a part ends; what follows is as it was. Other long lines are passed over
    series = [(0x80000000 | i * 4, i * 7 & 0xFFFF) for i in range(400)]; most = Console(con.text.decode().replace('= 30', '= 600'))
    for shift in range(20):
        for count in (54, 73, 400):
            codes = series[:count]; plus = '+'.join(f'{a:08X}+{v:04X}' for a, v in codes); bare = ' '.join(f'{a:08X} {v:04X}' for a, v in codes)
            for text in (f'cheat0_desc = "Long"\ncheat0_code = {" " * shift}"{plus}" ; end\ncheat0_enable = false\n{"; remark " * 300}\ncheat1_desc = "Next"\ncheat1_code = "80000001+0001"\n', f'[SLUS_005.94]\nLong\n{" " * shift}{bare}\n// {"x " * 900}\nNext\n80000001 0001\n'):
                card, s, last, _ = run(lib, {}, [pick, A, DOWN, A, WAIT | 60], {'SLUS-00594.txt': text.encode(), 'c': most.text}, None, 'c')
                assert parse(card[path], most)['SLUS_005.94'][0] == codes + [(0x80000001, 1)] and last.line[1:3] == ['Long', 'Next'] and not s[1].note[0], (shift, count, last.line, s[1].note)
    # a name that comes after its codes, when these left room for seven letters
    late = '\n'.join(['cheat0_code = "' + '+'.join(['80000000+0001'] * 60) + '"'] * 281 + ['cheat0_code = "' + '+'.join(['80000000+0001'] * 35) + '"', 'cheat0_desc = "Long name"']).encode()
    _, s, last, _ = run(lib, {}, [pick, 0], {'SLUS-00594.txt': late, 'c': con.text}, None, 'c'); assert last.line[1] == 'Long na' and last.note[0] == 'This cheat is too long for the core:', (last.line, last.note)
    # many games: full, then no room, and nothing lost
    con2 = Console(con.text.decode().replace('= 30', '= 600')); card = {}; games = {}
    for i in range(12):
        t = f'[SLUS_{i:03d}.00]\n#All\n' + '\n'.join(f'80{k:06X} {i:04X}' for k in range(500)); card, s, last, _ = run(lib, card, [('pick', f'{i}'), A, WAIT | 60, 0], {f'{i}': t.encode(), 'c': con2.text}, None, 'c')
        if last.right == 'Saved.': games[f'SLUS_{i:03d}.00'] = i
        else: assert last.note == ['Not saved: too many games have cheats on.', 'Turn off another game first.'] and last.bottom.endswith('B Leave Unsaved'), last.note
        assert {k: v[0][7][1] for k, v in parse(card[path], con2).items()} == games
    assert 3 <= len(games) < 12, len(games)
    # console files: bad ones are refused, nothing is written; without one no list is read
    base = con.text.decode()
    for i, (a, b) in enumerate((('name  = PlayStation', ''), ('tag   = PS1', ''), ('PS1', 'PS1PS'), ('PlayStation.bin', '../psx.bin'), ('PlayStation.bin', 'a/b.bin'), ('PlayStation.bin', 'psx.txt'), ('PlayStation.bin', '.bin'), ('id    =', 'x ='), ('AAAA_999.99', ''), ('AAAA_999.99', '_99'), ('AAAA_999.99', 'AAAA(.9'), ('AAAA_999.99', 'AAAA(.9)9'), ('AAAA_999.99', '(AAAA)'), ('AAAA_999.99', 'AAAA()'),
                                ('AAAA_999.99', 'A' * 16), ('8+4', '9+4'), ('8+4', '4x4'), ('8+4', '0'), ('10-11', '1'), ('= 30', '= 0'), ('= 30', '= 5000'), ('max   = 30', 'end = D2'), ('start = SLUS', 'start = SL1S'), ('start = SLUS_000.00', 'start = SLUS_000.000'))):
        assert a in base; t = base.replace(a, b, 1).encode()
        card, _, last, _ = run(lib, {}, [pick, A, B], {**one, 'c': t}, None, 'c'); assert not card and fixes(last) and last.line[0] == "Can't use this platform" and last.note == ['test.system has an error.', 'Reinstall the game core and try again.'], (i, last.note)
    long = b'A name that is much longer than its line, also in small letters\n80012344 0001\nShort\n80012348 0001\n'; over = small(shown(long.split(b'\n')[0].decode())) - 228; assert over > 0; round_ = 120 + 2 * over
    for n in (1, 59, 60, 61, 62, 75, 59 + 2 * over, 60 + 2 * over, round_ - 1, round_, round_ + 80):
        _, s, _, _ = run(lib, {}, [pick, WAIT | n, 0, DOWN, UP, WAIT | 5], {'SLUS-00594.txt': long, 'c': con.text}, None, 'c')
        t = n % round_; assert s[2].moved == (0 if t < 60 else min((t - 60) // 2, over)), ('moves', n, s[2].moved); assert s[4].pill == 2 and s[5].pill == 1 and s[5].moved == 0
    t = one['SLUS-00594.txt']
    for p in (DIR + 'a.txt', '/Assets/other/common/test/a.txt', DIR + 'x' * 90 + '/a.txt'):
        card, _, last, _ = run(lib, {}, [('pick', p), A, B], {p: t, DIR + 'test.system': con.text}); assert not card and fixes(last) and last.line[0] == 'Wrong folder', p
    # the name check's shared examples
    for l in (REPO / 'docs/name-check.tsv').read_text(encoding='utf-8').splitlines():
        if l[0] == '#': continue
        h, f = l.split('\t'); g = f.rsplit('/', 1)[-1]; g = g.rsplit('.', 1)[0] if '.' in g else g; f = 'any [SLUS-00001].cht'
        got, _, _, _ = run(lib, {}, [('pick', f), A, B], {f: b'; game = ' + g.encode() + b'\nA\n80000000 0001\n', 'c': con.text}, None, 'c'); assert list(parse(got[path])) == [named('SLUS_000.01', int(h, 16))], (l, parse(got[path]))
    # nothing on the card yet
    _, s, last, _ = run(lib, {}, [0], {}); overview_empty(last)
    # the entry for somebody without a list
    p = DIR + 'How to add cheats.cht'; _, _, last, _ = run(lib, {}, [('pick', p), A], {p: b'x'}); assert last.line == ['Add a cheat list', *BY_PLUGIN] and last.note == MORE and not last.bottom, (last.line, last.note)
    # an original and its Rev 1 have one code: each keeps its own cheats, a list without a name comes after them, and the overview shows whole names
    v = {'Spyro - Year of the Dragon (USA) (GameShark) [SLUS-01467].cht': b'; game = Spyro (USA)\nA\n80000000 0001\n', 'Spyro - Year of the Dragon (USA) (Rev 1) [SLUS-01467].cht': b'; game = Spyro (USA) (Rev 1)\nA\n80000000 0002\n',
         'any [SLUS-01467].cht': b'A\n80000000 0003\n', 'c': con.text}; n = [('pick', k) for k in v][:3]; k0, k1 = (named('SLUS_014.67', name_sum(b'Spyro (USA)' + x)) for x in (b'', b' (Rev 1)'))
    card, s, last, _ = run(lib, {}, [n[2], A, n[0], A, n[1], A, B], v, None, 'c'); got = parse(card[path]); assert [(k, g[0][0][1]) for k, g in got.items()] == [(k1, 2), (k0, 1), ('SLUS_014.67', 3)], got
    assert last.line[1:4] == ['any', 'Spyro - Year of the Dragon (USA)', 'Spyro - Year of the Dragon (USA) (Rev 1)'], last.line
    # names that differ only after 39 letters are drawn again
    _, s, last, _ = run(lib, card, [n[1], B, A], v, None, 'c'); assert last.switch[1] == 3 and last.right == 'SLUS_014.67', last.note
    # the game's file got another name: the choices go along by themselves, once
    w = {**v, n[1][1]: b'; game = Spyro 3 (USA)\nA\n80000000 0002\n'}; k3 = named('SLUS_014.67', name_sum(b'Spyro 3 (USA)'))
    card, s, last, _ = run(lib, card, [n[1], WAIT | 60, 0], w, None, 'c'); assert last.right == 'Saved.' and last.switch[1] == 3 and set(parse(card[path])) == {k0, k3, 'SLUS_014.67'}, parse(card[path])
    before = card; card, s, last, _ = run(lib, card, [n[1], WAIT | 60, B], w, None, 'c'); assert card == before
    # two lists of one game with the same cheat: each its own choices
    w = {n[0][1]: v[n[0][1]], n[2][1]: b'A\n80000000 0001\n', 'c': con.text}; card, s, last, _ = run(lib, {}, [n[2], A, n[0], B], w, None, 'c'); assert set(parse(card[path])) == {'SLUS_014.67'} and s[3].switch[1] == 1
    # another name and other cheats: nothing goes along, and the old entry stays as it was, also when another game is saved
    card, _, _, _ = run(lib, {}, [n[0], A, n[2], A, B], v, None, 'c'); w = {**v, n[0][1]: b'; game = New (USA)\nB\n80000010 0001\n'}
    card, s, last, _ = run(lib, card, [n[0], B, UP, X, X], w, None, 'c'); assert set(parse(card[path])) == {k0}, parse(card[path])
    card, s, last, _ = run(lib, card, [n[0], A, B], w, None, 'c'); assert set(parse(card[path])) == {k0, named('SLUS_014.67', name_sum(b'New (USA)'))}, parse(card[path])
    # a name too long for its line leaves the explanation under it alone
    f = DIR + 'test/Spyro - Year of the Dragon and a long subtitle (USA) (Rev 1) [SLUS-00594].txt'; card, _, last, _ = run(lib, {}, [('pick', f), A, B], {f: t, DIR + 'test.system': con.text}, None, None, True)
    assert parse(card[path]) and last.note == ['', ''] and last.line[1].endswith('(Rev 1)'), last.note
    # a deleted cheat file: its cheats go off at the next start, all of them, and nothing else changes
    A_, B_, C_ = (f'Game {x} [SLUS-0000{i}].cht' for i, x in enumerate('ABC', 1)); three = {x: b'A\n80000000 000%d\n' % i for i, x in enumerate((A_, B_, C_), 1)}; three['c'] = con.text; picks = [('pick', A_), A, ('pick', B_), A, ('pick', C_), A, B]
    full_, _, _, _ = run(lib, {}, picks, three, None, 'c'); ids = [f'SLUS_000.0{i}' for i in (1, 2, 3)]; assert set(parse(full_[path])) == set(ids) and len(listed(full_)) == 3
    for lost in ((A_,), (B_, C_), (A_, B_, C_)):
        left = {k: v for k, v in three.items() if k not in lost}; card, _, last, _ = run(lib, full_, [0], left, None, 'c'); want = [i for i, x in zip(ids, (A_, B_, C_)) if x not in lost]
        assert set(parse(card[path])) == set(want) and all(parse(card[path])[i] == parse(full_[path])[i] for i in want) and listed(card) == [f'test/{x}' for x in (A_, B_, C_) if x not in lost], (lost, parse(card[path]), listed(card))
        assert (last.line[0], last.note) == (('Platforms', REMOVED) if want else ('No cheats found', last.note)), last.note
        again, s, last, _ = run(lib, card, [A], left, None, 'c'); assert again == card and (not want or last.note == ['', '']), 'said once'
    # a file the card can't open for another reason, or a file that can't be written: nothing goes off for good, and the pages work
    card, s, last, _ = run(lib, full_, [A, A], {**three, B_: None}, None, 'c'); assert card == full_ and last.line[0] == 'Game A' and s[1].switch[1:4] == [3, 3, 3]
    card, s, last, _ = run(lib, full_, [A], {k: v for k, v in three.items() if k != B_}, 0, 'c'); assert card[path] == full_[path] and last.line[:4] == ['PlayStation', 'Game A', 'Game B', 'Game C'] and last.switch[1:4] == [3, 3, 3], last.line
    card, s, last, _ = run(lib, full_, [('pick', A_), B], {k: v for k, v in three.items() if k != C_}, None, 'c', True); assert set(parse(card[path])) == set(ids[:2]) and s[-1].switch[1] == 3 and last.note == REMOVED and last.switch[1:4] == [3, 3, 0], 'picked first, then the page'
    # renamed and picked at the start, also after another list: the choices go along
    new = 'Game B (USA) [SLUS-00002].cht'; ren = {**{k: v for k, v in three.items() if k != B_}, new: three[B_]}
    for once in (True, False):
        card, s, last, _ = run(lib, full_, [('pick', new), DOWN, UP] if once else [('pick', A_), ('pick', new), DOWN, UP], ren, None, 'c', True); assert last.line[0] == 'Game B (USA)' and last.switch[1] == 3, (once, last.line, last.switch)
    # two consoles in one session: each list goes to its own file; a folder without a console leaves nothing of the last one
    nes = CONSOLES[4]; b = b'cheat0_desc = "Lives"\ncheat0_code = "SXIOPO"\n'; files = {DIR + 'test/SLUS-00594.txt': t, DIR + 'test.system': con.text, DIR + 'NES/b.cht': b, DIR + 'NES.system': nes.text, DIR + 'q/a.txt': t}
    card, _, last, _ = run(lib, {}, [('pick', DIR + 'test/SLUS-00594.txt'), A, B, ('pick', DIR + 'NES/b.cht'), A, B, ('pick', DIR + 'q/a.txt'), X, X], files, None, None, True)
    assert alone(card) == good and len(parse(card[nes.file], nes)) == 1 and last.line[0] == 'No cheats found' and last.bottom == 'B Back' and not any(k.startswith(DIR + 'q') for k in card), last.line
    # the plugin's list: games of two consoles, their marks, two devices of one game; no pick needed. Lines that are no path are left out
    p = {'test/Alpha (USA) (GameShark) [SLUS-00001].cht': b'A\n80000000 0001\n', 'test/Alpha (USA) (Xploder) [SLUS-00001].cht': b'A\n80000000 0002\n', **{f'test/Beta {i} (USA) (GameShark) [SLUS-0001{i}].cht': b'A\n80000000 0001\n' for i in range(9)}, 'NES/b.cht': b}
    files = {**{DIR + k: v for k, v in p.items()}, DIR + 'test.system': con.text, DIR + 'NES.system': nes.text}; text = '; made by the plugin\n' + '\n'.join(p) + '\n/x.cht\nno path\n' + 'x' * 71 + '/a.cht\ntest/' + 'y' * 240 + '.cht\ntest/Gone.cht\n'; games = {GAMES: text.encode()}; k = list(p)
    card, s, last, _ = run(lib, games, [0, A, A, A, B, DOWN, DOWN, RIGHT, RIGHT, DOWN, UP, A, B, B, X, DOWN, A, A, A, B, B, B, UP, A, B, X], files); g = parse(card[path]); at = [(x.line, x.switch, x.pill) for x in s]
    alpha = ['Alpha (USA) (GameShark)', 'Alpha (USA) (Xploder)']; beta = [f'Beta {i} (USA)' for i in range(9)]; both_ = ['Platforms', 'PlayStation', nes.name, '', '', '', '']
    assert s[1].line == both_ and s[1].pill == 1 and not any(s[1].switch) and s[1].bottom == 'A Open' and under(s[1]) and s[1].side == ['PS1', 'NES', '', '', '', ''], (at[1], s[1].side)
    assert s[2].line == ['PlayStation'] + alpha + beta + ['Gone', '', ''] and s[2].pill == 1 and not any(s[2].switch) and s[2].bar[1] == 0, at[2]
    assert s[5].switch[1:4] == [3, 0, 0] and s[5].line == s[2].line and s[7].pill == 3 and s[8].line == s[2].line == s[10].line and [x.pill for x in s[8:12]] == [12, 12, 1, 12], at[5:12]
    assert s[12].line[0] == 'List not found' and s[12].note[1].startswith('If you') and s[13].line[11] == beta[8] and s[13].pill == 11 and s[14].line == both_ == s[15].line and not any(s[14].switch) and s[14].pill == 1 and s[14].bottom == 'A Open', at[12:16]
    assert s[17].line[:3] == [nes.name, 'b', ''] and s[18].line[:2] == ['b', 'Lives'] and s[20].switch[1] == 3 and s[21].line == both_ and not any(s[21].switch) and s[21].pill == 2 and s[22].line == both_ and s[24].line == s[13].line and s[25].pill == 1 and last.line == both_, at[16:]
    both_on = card; assert listed(card) == k and set(g) == {'SLUS_000.01'} and g['SLUS_000.01'][2] == k[0] and len(parse(card[nes.file], nes)) == 1
    # a picked list is added at the end, also the first one; one that was there is not; one without cheats is not
    for start, add in (({}, []), (games, k + ['test/Gone.cht'])):
        card, _, last, _ = run(lib, start, [('pick', DIR + 'test/own [SLUS-00099].cht'), B, ('pick', DIR + k[1]), B, ('pick', DIR + 'test/none.cht'), B], {**files, DIR + 'test/own [SLUS-00099].cht': b'O\n80000000 0009\n', DIR + 'test/none.cht': b'nothing'}, None, None, True)
        assert listed(card) == (add + ['test/own [SLUS-00099].cht'] if add else ['test/own [SLUS-00099].cht', k[1]]) and last.line[last.pill] == ('Alpha (USA) (Xploder)' if add else 'Alpha (USA)'), (listed(card), last.line)
    _, s, last, _ = run(lib, both_on, [0, A, A, B], {**files, DIR + 'test.system': b'nonsense'}); assert s[1].line == ['Platforms', 'test'] + both_[2:] and s[1].side[:2] == ['', 'NES'] and s[3].line[0] == "Can't use this platform" and s[3].bottom == 'B Back' and last.line == s[2].line and s[2].line[0] == 'test', s[3].line      # its console file has the name: now only the folder is known
    # a list with a disc in its name: the plugin's * after the mark says that it is for all discs, and then the disc is left out, unless two lists would read the same
    d = {'Final (USA) (Disc 1) (GameShark) [SLUS-00021].cht': ('-*', 'Final (USA)'), 'Hero (USA) (Disc 1) (Greatest Hits) (GameShark) [SLUS-00022].cht': ('+*', 'Hero (USA) (Greatest Hits)'), 'Ivy (USA) (Disc 1) (GameShark) [SLUS-00023].cht': ('-', 'Ivy (USA) (Disc 1)'), 'Ivy (USA) (Disc 2) (GameShark) [SLUS-00024].cht': ('-', 'Ivy (USA) (Disc 2)'),
         'Joy (USA) (Disc 1) (GameShark) [SLUS-00025].cht': ('-*', 'Joy (USA) (Disc 1) (GameShark)'), 'Joy (USA) (Disc 1) (Xploder) [SLUS-00025].cht': ('-*', 'Joy (USA) (Disc 1) (Xploder)'), 'Kim (USA) (Disc A) (GameShark) [SLUS-00026].cht': ('-*', 'Kim (USA)'), 'Lea (USA) (GameShark) [SLUS-00027].cht': ('-*', 'Lea (USA)'),
         'Max (USA) (Disc 1) (GameShark) [SLUS-00028].cht': ('-*', 'Max (USA)'), 'Max (USA) (Disc 2) (GameShark) [SLUS-00029].cht': ('-', 'Max (USA) (Disc 2)')}
    of = {GAMES: ''.join(f'test/{n}|{m}\n' for n, (m, _) in d.items()).encode(), COPIES: b'test/Hero (USA) (Disc 1) (Greatest Hits) (GameShark) [SLUS-00022].cht\n+Hero\n+Hero 2\n'}
    card, s, last, _ = run(lib, of, [A, A, A, B, DOWN, A, B, DOWN, A, B, ('pick', DIR + 'test/' + list(d)[0]), 0], {DIR + 'test.system': con.text, **{DIR + 'test/' + n: b'A\n80000000 0001\n' for n in d}})
    assert s[1].line[1:11] == [t for _, t in d.values()] and [s[2].line[0], s[6].line[0], s[9].line[0], last.line[0]] == ['Final (USA)', 'Hero (USA) (Greatest Hits)', 'Ivy (USA) (Disc 1)', 'Final (USA) (Disc 1)'] and s[6].note == ONLY and card[GAMES].startswith(of[GAMES]), ([x.line for x in s], card[GAMES])
    # many games: the first 2,400 that fit
    for n, w, end in ((2500, 2, 2399), (1500, 180, 673)): _, s, last, _ = run(lib, {GAMES: '\n'.join(f'test/{i} {"n" * w}.cht' for i in range(n)).encode()}, [0, A, UP], files); assert s[2].line[1].startswith('0 nn') and last.line[14].startswith(f'{end} nn') and last.bar[1] == 8, last.line
    # a card that is cut while the list of games is written: nothing else is touched, and the next pick adds its own
    for cut in range(3):
        half, _, _, _ = run(lib, games, [('pick', DIR + 'test/own.cht'), B, B], {**files, DIR + 'test/own.cht': b'[SLUS_000.99]\nO\n80000000 0009\n'}, cut, None, True); assert set(half) == {GAMES}
        again, _, last, _ = run(lib, half, [('pick', DIR + 'test/own.cht'), B], {**files, DIR + 'test/own.cht': b'[SLUS_000.99]\nO\n80000000 0009\n'}, None, None, True); assert listed(again)[-1] == 'test/own.cht' and last.line[last.pill] == 'own'
    return True


IN_PLACE = {'place-mark-old': ('if (con.in_place) mark_list(list_path, lit); if (moved)', 'if (moved)'), 'place-check': ("if (now ? c[i] != now[i] : i ? 0 : c[i] != '=') return NOT_THERE;", ''), 'place-short': ('if (n > size || at > size - len) return NOT_THERE;', ''), 'place-end': ('if (base + n > size) base = size - n < at ? size - n : at;', ''),
            'place-long': ('len > 5 ? "false" : "0"', '"false"'), 'place-one': ('len > 4 ? "true" : "1"', '"true"'), 'place-left': ("i + n < len ? ' ' : (u8)v[i + n - len]", "i > n ? ' ' : (u8)v[i - 1]"), 'place-again': ('if (now_there < 3) code[c][1] = len | now_there << 8;', ''),
            'place-mark': ('mark_list(list_path, count_on()); doing', 'doing'), 'place-mark-to': ("to ? '*' : '-'", "'*'"), 'place-quote': ("if (*q == '\"') q++;\n            if (q - is", 'if (q - is'), 'place-heading': ('if (kind == 2 && !n) { ncheats--; ncodes--; skip = 1; }', ''),
            'place-1': ("(n == 1 && *q == '1')", '0'), 'place-none': ('unknown[ncheats - 1] = 8; } }', 'unknown[ncheats - 1] = 0; } }'), 'place-at': ('cut = 0; line_at = rd_pos - (end - at);', 'cut = 0; line_at = rd_pos;'), 'place-tag': ('con.in_place ? tag_in(i) : tag()', 'tag()'),
            'place-lines': ("mark_of(i)[-1] = '|';", ''), 'place-lines-back': ("names[i] == '\\n' || names[i] == '|'", "names[i] == '\\n'"), 'place-off': ('else if (k & X && !open_name', 'else if (0 && !open_name'), 'place-new': ('any & SAVED ? "*"', '0 ? "*"'), 'place-fit': ('con.in_place ? 32 : con.max', 'con.max')}
FAULTS = {'discs-never': ("return mark_of(i)[1] == '*'; }", 'return 0; }'), 'discs-always': ("return mark_of(i)[1] == '*'; }", 'return 1; }'), 'discs-end': ("if (has(to + j, \" (DISC \") &&", "if (j + 9 == i && has(to + j, \" (DISC \") &&"),
          'discs-two': ('{ all_discs = 0; title_of(p, to, PATH, 1); return; }', '{ title_of(p, to, PATH, 1); return; }'), 'discs-next': ('{ all_discs = is_whole(shown[j]); title_of(', '{ title_of('), 'discs-row': ('all_discs = is_whole(shown[i]); title_of(', 'title_of('),
          'discs-page': ("== '+'; all_discs = is_whole(shown[cur]);", "== '+';"), 'discs-pick': ('new_list = all_discs = 0;', 'new_list = 0;'),
          'copy-sum': ('ids[3] = at_copy ? sums[at_copy - 1] : 0; }', '}'),
          'copy-title': ('at_copy ? copy_name : list_name', 'list_name'),
          'copy-own': ('(!t[3] || t[3] == sums[i - 1])) on[i] = 1;', 't[3] == sums[i - 1]) on[i] = 1;'),
          'copy-mark': ('(!t[3] || t[3] == sums[i - 1])) on[i]', '1) on[i]'),
          'copy-every': ('on[0] &= on[i]; }', '}'),
          'copy-other': ('if (same(path_of(t), list) && (!t[3]', 'if ((!t[3]'),
          'copy-lists': ('else if (j && tlen < PATH &&', 'else if (tlen < PATH &&'),
          'copy-all': ('copy by itself.", BLUE)', 'copy by itself.", RED)'),
          'copy-kept': ('if (!con.in_place && !ncopies) for', 'if (!con.in_place) for'),
          'copy-after': ('open_there(list, 0); ncopies = at_copy = 0;', 'open_there(list, t);'),
          'copy-after2': ('open_there(list, 0); ncopies = at_copy = 0;', 'open_there(list, 0); ncopies = 0;'),
          'copy-any': ('if (find_game() == img[3]) ids[3] = 0;\n', '\n'),
          'copy-clear': ('on[c] &= 192;', 'on[c] &= 193;'),
          'copy-some': ('if (!(on[c] & 1)) on[c] &= 128;', ';'),
          'copy-now': ('this_copy(6);', 'this_copy(7);'),
          'copy-only': ('if (!at_copy && !n && !discs) return', 'if (!n && !discs) return'),
          'copy-fast': ('if (!at_copy && !n && !discs) return', 'if (!at_copy && !discs) return'), 'copy-discs': ('!n && !discs) return', '!n) return'), 'copy-discs2': ('!e && !discs) {', '!e) {'), 'copy-discs3': ("discs |= text[0] == '*';", "discs = text[0] == '*';"), 'copy-discs4': ('j = discs = name_at', 'j = name_at'),
          'copy-changed': ('(u >> 7) != (u >> 6 & 1)) on[c]', '1) on[c]'),
          'copy-one': ('at_copy ? i == at_copy - 1 :', 'at_copy ? 1 :'),
          'copy-most': ('if (count_on() > con.max) e = 2; else e =', 'e ='),
          'copy-back': ('this_copy(7); load_image(); return e;', 'this_copy(7); return e;'),
          'copy-page': ('this_copy(7); return 0;', 'this_copy(0); return 0;'),
          'copy-said': ('no > 1 ? "Turn some off there first." :', ''),
          'copy-stale': ('if (mine(t) && j == ncopies)', 'if (0)'),
          'copy-size': ('if (t[5] != a[5]) e = 1; else for', 'for'),
          'copy-differ': ('e |= img[(t[4] >> 2) + j] != img[(a[4] >> 2) + j];', ';'),
          'copy-join': ('if (n == ncopies && !e && !discs) {', 'if (0) {'),
          'copy-count': ('if (n == ncopies && !e && !discs) {', 'if (!e && !discs) {'),
          'copy-bit': ('if (on[c] & 1) n += pairs(c);', 'if (on[c]) n += pairs(c);'),
          'copy-bit2': ('if (on[c] & 1) {\n', 'if (on[c]) {\n'),
          
          'copy-first': ('cur = at; top = failed', 'cur = 0; top = failed'), 'copy-few': ('if (i < 3) return 0;', 'if (i < 2) return 0;'), 'copy-table': ('if (i < 3) ngames = there;', ''), 
          'copy-letters': ("*p < ' ' || *p > '~' ? '?' : *p; p++; }", "*p; p++; }"), 'copy-gone': ('else rebuild(i--, 0); ', ';'), 'copy-pick': ('if (!open_copies(chosen)) open_list(LIST_SLOT', 'open_list(LIST_SLOT'),
          'copy-error': ('if (e && e != 3) { card_error(copies_file, e); return 1; }', ''), 
          'help-middle': ('y -= HELP / 2;', 'y -= HELP / 3;'), 'no-margin': ('here[0] ? TEXT_X : MENU_X', 'TEXT_X'), 'margin-edge': ('p[2] &= 0x07FFFFFF;', ''), 'margin-pill': ('? n : n | 16', '? n : n'), 'margin-room': ('room = text_end(sw) - text_x', 'room = text_end(sw) - 12'), 'six': ('seen = a[0] ? SMALL_ROWS_SEEN - 2 : SMALL_ROWS_SEEN;', 'seen = SMALL_ROWS_SEEN - 2;'), 'end-gap': ('if (top + seen > ncheats) top', 'if (0) top'), 'step-last': ('g != cur && g != last', 'g != cur'), 'step-stale': ('again = was_seen = 0;', 'again = 0;', 'no_pill(); was_seen = 0; lifted', 'no_pill(); lifted'),      # either of the two is enough
          'bar-list': ('if (!small_rows) a <<= 1;', 'a <<= 1;'), 'message-games': ('bar(top, rows); if (a[0] || noted)', 'bar(top, rows); if (a[0])'), 'message-more': ('if (!here[0] && !a[0])', 'if (!a[0])'), 'message-stays': ('bar(top, ncheats); if (a[0] || noted) notes', 'bar(top, ncheats); if (a[0]) notes'), 'red-news': ('a == fault ? RED', '!sure ? RED'), 'red-games': ('a == fault ? RED : 0', '0'), 'blue': ('Load Cheat File."; colour = BLUE; }', 'Load Cheat File."; }'), 'blue-red': ('Load Cheat File."; colour = BLUE; }', 'Load Cheat File."; colour = RED; }'), 'red-help': ('steps == PLUGIN ? BLUE : RED', 'RED'), 'red-slow': ('Please wait...", "", 0)', 'Please wait...", "", 1)'), 'red-dead': ('if this stays.", 1)', 'if this stays.", 0)'), 'side': ('con.in_place ? tag_in(i) : tag();', '0;'), 'side-top': ('side_at = top;', ''), 'side-more': (' && side_at + n <= TAGS', ''), 'gap-line': ('line(SMALL_ROWS_SEEN - 1, STR(""), 0);', ''), 'page-by': ('cur = cur + seen < ncheats ? cur + seen', 'cur = cur + ROWS < ncheats ? cur + ROWS'), 'list-small': ('here[0] ? TEXT_X : MENU_X, here[0] != 0', 'here[0] ? TEXT_X : MENU_X, 0'), 'news-stays': ('if (k & 15 && !failed) {', 'if (k & 15 && full) {'),
          'right-edge': ('SWITCH_X + 10 - width', 'SWITCH_X + 4 - width'), 'pill-stays': ('if (move_line >= SMALL_ROWS_SEEN - 1) no_pill();', ''), 'no-code': ('? (const char *)id : ""', '? "" : ""'),
          'no-spare': ('spare = 1; u32 e = write_image(); spare = 0;', 'u32 e = 0;'), 'no-finish': ('if (!how) return e;', 'if (how < 99999) return e;'), 'spare-any': ('(how == 1 || how == img[4])', '1'),
          'spare-lost': ('    if (n && n != 100) return n;       // the card, not the file\n', ''), 'spare-after': ('return e ? e : write_image(); }', 'return e; }'), 'cross': ('while ((s = status()) & ST_BUSY) {', 'while ((s = status()) & ST_BUSY && frame() - t < 600) {'), 'once': ('|| n == 5) return e;', '|| 1) return e;'), 'no-reopen': ('if (n && slot == FILE_SLOT', 'if (0 && slot == FILE_SLOT'), 'silent': ('if (f > 180 && !said)', 'if (0)'), 'no-hint': ('f > 1800 &&', '0 &&'),
          'games-lost': ('if (n && n != 3) { ngames = 0;', 'if (0) { ngames = 0;'), 'games-cut': ('if (terr) n = 2;', ''), 'image-lost': ('if (apf(READ, FILE_SLOT, 0, img, 32)) { new_image(); return 101; }', 'if (apf(READ, FILE_SLOT, 0, img, 32)) { new_image(); return 0; }'),
          'not-there': ('if (n) return card_error((const char *)file, n);\n', 'if (n) return n;\n'), 'bad-console': ('return terr ? card_error((const char *)file, 2) : 1;', 'return 1;'), 'blamed': ('return n == 100 ? 1 : card_error((const char *)con.file, n);', 'return 1;'), 'pulled': (' && !open_name((const u8 *)games_file, 0, 0)) {', ') {'),
          'try-again': ('steps == CHECK ? A : 0)', 'steps == CHECK ? 0 : 0)'), 'list-gone': ('if (e == 3) { copy(gone', 'if (e) { copy(gone'), 'lift-stays': ('place(0, here[0]', 'place(lifted, here[0]'), 'lift-dirty': ('*p++ = 0;\n', 'p++;\n'),
                    'optional-id': ('read_id_by(s, bracket, pattern_length()) || ', ''), 'no-optional': ("if (last[i] == ' ') len = con.opt;", ';'), 'sum': ('sum += code[j][0] + code[j][1];', 'sum += code[j][0];'), 'limit': ('if (count_on() > con.max) { on[cur]', 'if (count_on() > con.max + 1)'),
          'offset': ('t[4] = n << 2; for', 't[4] = s[4]; for'), 'game-name': ('{ t[7] = n << 2; for', '{ for'), 'keep': ('m += i != k;', 'm += 1;'), 'end-codes': ('if (pairs(c) != j - first[c])', 'if (0)'), 'end-twice': ('+ (con.ends && (code[l][0] != con.end[0] || code[l][1] != con.end[1]))', '+ con.ends'),
          'header-first': ('(e = apf(WRITE, FILE_SLOT, 0, zero, 32))) return e;\n    doing = "create"', '0) return e;\n    doing = "create"'), 'foreign': ('return was ? 100 : 0;', 'return other ? 0 : 0;'), 'room': ('if (n + 8 + len + (count << 1) > IMG / 4) return 0;', ''),
          'tail': ('{ base = rd_size - 4; len = 4; }', 'return -1;'), 'types': ('!(con.types[top >> 3] >> (top & 7) & 1) ? 2 : 1', '1'), 'blank': ('r == 2 || q == 2 ? 3 :', ''), 'dash': ("**s == '-' && x", '0'),
          'choices': ('from += pairs(c);', ''), 'codes-first': ('if ((desc || codes) && no != number)', 'if ((desc || codes) && desc)'), 'name-id': ("(digits || last == '[')", '0'), 'any-word': ("(digits || last == '[') && read_id(p + i, !digits)", 'read_id(p + i, 0)'), 'crc': ('*s + 32 : *s;', '*s : *s;'), 'folder': ('separator(v[i])))) e = 1;    //', "1))) e = 1;    //"),
          'first': ('new_size = slot_size(LIST_SLOT);', 'new_size = 0;'), 'number-order': ('path[64] = swap(flags);', 'path[64] = flags;'), 'size-order': ('path[65] = swap(size);', 'path[65] = size;'), 'not-made': ('if (slot_size(FILE_SLOT) != n) return NOT_MADE;', ''),
          
          'own-open': ('if (picked(&size) == LIST_SLOT)', 'if (picked(&size))'), 'cut-file': ('if (n > there) { new_image(); return 100; }', ''), 'step-name': ('doing = "create"; if ((e = open_file(', 'if ((e = open_file('), 'again-asks': ('&& !(sure && k & A)', ''), 'again-id': ('if (of) for (i = 0; i < 16; i++) id[i] = its[i];\n    else ', ''), 'known-path': ('if (j && p[j] == list_path[j])', 'if (0)'), 'half-path': ('if (j && p[j] == list_path[j])', 'if (j)'),
          'wait': ('>= 45', '>= 40'), 'fail-leaves': ('if (leave && !failed) return;', 'if (leave) return;'), 
          'other-list': ('new_list = 1; return NEW;', 'new_list = 1; return 0;'), 'path': ('to[n++] = ((u32 *)list_path)[j];', 'n++;'), 'path-kept': ('n <= 8 + PATH / 4 ? n : 8', '0 ? n : 8'), 'bar-long': ('all > seen && len < 8', '0'), 'part-end': ('sizeof text - 44', 'sizeof text - 12'), 'part-quote': ("{ text[r] = 0; on = 0; break; }", '{ break; }'), 'part-rest': ('if (over) continue; at--;', 'at--;'), 'part-cut': ('at--; cut = 1; break;', 'continue;'), 'part-kept': ('line_part(r);', 'line_part(0);'), 'fewer': ('MAX_CHEATS 2400u', 'MAX_CHEATS 2399u'), 'fewer-codes': ('ROOM 132096u', 'ROOM 133112u'), 'code-room': ('(ncodes << 3) + 8 > name_at', '(ncodes << 3) > name_at'), 'name-room': ('(ncodes << 3) + 42;', '0;'), 'name-late': ('if (most >= left) most = left - 1;', ''), 'bar-size': ('share(seen, all) : 0', 'share(5, all) : 0'), 'title': (" && !(i && p[i] == '[')", ''), 'start': ('con.start[i] ? con.start[i] :', ''), 'full': ('if (full) too_many();', ''), 'hint': ('if (!unknown[cur] && !full) add(on', 'add(on'), 'blank-why': ('? 3 : !(con', '? 2 : !(con'), 'chosen-switch': ('if (chosen && sw) sw ^= 2;', ''), 'switch-room': ('sw ? 0xFFFF0000 : 0xFFFFFFFE', '0xFFFFFFFE'), 'which-folder': ("if (p[n] != '/') return 1;", ''), 'edge': ('p[0] &= 0x000FFFFF;', ';'), 'letters': ('p[1] |= r << (32 - s);', 'p[1] |= 0;'), 'rest': ('t < 60 ? 0', 't < 30 ? 0'), 
          'names-one': ('ids[3] = ncopies ? 0 : check;', ';'), 'moved': ('moved = 1; if (find_game()', 'if (find_game()'), 'not-moved': ('|| !same_id(t, 12) ||', '|| 1 ||'), 'moved-any': ('if (!list_path[0] || !same(path_of(t), list_path) || ', 'if ('), 'keep-pick': ('leave = new_list; find', 'leave = 0; find'), 'button-letter': ("&& s[1] == ' ') { draw_rows", "&& s[1] == 1) { draw_rows"), 'button-swapped': ("*s == 'A' ? 0 : *s == 'B' ? 1 : 2", "*s == 'A' ? 1 : *s == 'B' ? 0 : 2"), 'button-x': ("*s == 'B' ? 1 : 2", "1"), 'button-step': ('11); x += 12;', '11); x += 11;'), 'all-grey': ('to && !unknown[i]', 'to'), 'all-fit': ('fit = lit && lit <= (con.in_place ? 32 : con.max);', 'fit = lit > 0;'), 'all-fit-1': ('lit && lit <= (con.in_place', 'lit && lit < (con.in_place'), 'all-none': ('fit = lit && lit <=', 'fit = lit <='), 'all-left': ('set_all(0); choices();', 'old_choices();'),
    'all-no': ("if (k & X) all = 1; if (!(k & NEW)) k = 0;", "all = 1; k = 0;"), 'all-key': ('if (!(k & NEW)) k = 0;', ''), 'all-lit': ('changed = frame(); lit = count_on();', 'changed = frame();'), 'busy-low': ('lift(10)', 'lift(9)'), 'busy-grey': ('i == 3 || i == 4 ? GREY', 'i == 4 ? GREY'), 'gone-any': ('open_name(p, 0, 0) == 3 &&', 'open_name(p, 0, 0) &&'), 'gone-old': ('!leave && path_of(game(i))[0] && ', '!leave && '), 'gone-on': ('!leave && path_of(game(i))[0] && ', '0 && '), 'gone-one': ('if (gone[0]) goto again;', ''), 'gone-loop': ('if (save_image()) { leave = 1; mark_games(like); } else {', 'save_image(); {'), 'gone-quiet': ('note2 = "Its cheats are off now.";', 'note = "";'), 'moved-else': ('else load_image(); }', '}'), 'front': ('!i != !!ids[3]', 'i'), 'name-sum': ('h = (h << 5) + h + *s++', 'h = (h << 5) + *s++'), 'gamer': ("if (*s++ != '=') return;", 's++;'),
          'how-to': ('put(i + 1, say[step[set][i]]', 'put(i + 1, say[step[0][i]]'), 'which-steps': ('put(i + 1, say[step[set][i]]', 'put(i + 1, say[step[set == 4 ? 3 : set][i]]'), 'middle': ("while (*s == ' ' || width(s, step) > end - x) s++;", ';'),
          'marks': ('if (j < ngames) on[j] = 1;', ''), 'call-none': ('copy(name, mark_of(j), 24);', ''), 'call-folder': ("if (only_name(j) && same_folder(game_path(j), game_path(i)))", 'if (only_name(j))'), 'call-game': ('if (only_name(i) || (here[0]', 'if ((here[0]'), 'call-tag': ('(only_name(j) || !same_folder(game_path(j), game_path(i)))', '!same_folder(game_path(j), game_path(i))'),
          'call-title': ("platform_name(here[0] ? here : (const u8 *)\"Platforms/\", folder, 64);", 'copy(folder, here[0] ? here : (const u8 *)"Platforms", 64);'), 'call-short': ('i < 24 && mark[i]', 'i < 5 && mark[i]'), 'call-page': ('platform_name(file, con.name, 24);', 'copy(con.name, file, 24);'), 'call-console': ('if (!con.in_place) copy(name, con.name, 24);', 'if (0) ;'), 'unlisted': ('if (j == ngames) add_game(p, no_mark);', ''), 'one-page': ('(here[0] && !same_folder(game_path(i), here))', '0'), 'folder-twice': ('for (j = here[0] ? n : 0;', 'for (j = n;'), 'marked': ('= here[0] && on[i];', '= on[i];'), 'back-where': (' : same_folder(game_path(shown[i]), chosen)) cur = i;', ' : 0) cur = i;'), 'beside': ('if (same(next, to))', 'if (0)'), 'pick-lost': ('if (!title[0]) { copy(new_pick', 'if (0) { copy(new_pick'), 'pick-any': ('if (!title[0]) { copy(new_pick', '{ copy(new_pick'), 'pick-twice': ('if (i == ngames) { add_game(new_pick, new_mark); write = 1; }', 'add_game(new_pick, new_mark); write = 1;'), 'gone-stays': ('if (e == 3) { copy(gone, list, PATH); ', 'if (e == 3) { '), 'gone-pick': ('i < ngames && !same(game_path(i), new_pick)', 'i < ngames && i < 1'),
          'no-path': ("if (!i || i >= 70 || !text[i] || text[0] == ';') continue;", ''), 'long-path': ('text[i] = 0; if (i >= PATH) continue;', 'text[i] = 0;'), 'other-off': ('if (!same(file, chosen)) { i++; continue; }', ''), 'pool': ('|| at + PATH + 28 > sizeof store.all) return;', ') return;'), 'chosen-game': ('? same(game_path(shown[i]), chosen) :', '? 0 :'),
          'too-long': ('if (pairs(c) > con.max) unknown', 'if (pairs(c) >= con.max) unknown'), 'too-long-ok': ('if (pairs(c) > con.max) unknown', 'if (0) unknown'), 'device': ('i -= j; break;', 'break;'), 'table': ('t[4] < 32 || t[4] > n ||', '')}

# half a write, what is in the file after a failed one, and what is said about it
IN_PLACE |= {'half-word': ('(n == 4 && has(q, "TRUE"))', "upper(*q) == 'T'"), 'half-on': ("*q == '0') ? 0 : 2;", "*q == '0') ? 0 : 1;"), 'half-stays': ("*q == '0') ? 0 : 2;", '1) ? 0 : 2;'), 'half-bits': ('on[c] = code[c][1] >> 8 & 1;', 'on[c] = code[c][1] >> 8;'),
             'half-none': ('q - is > 1)', 'q - is > 3)'), 'back-not-read': ('if (c[i] != new[i]) good = 0;', ''), 'back-old': ('if (now_there < 3) code', 'if (!e) code'), 'back-page': ('old_choices(); at = doing;', 'at = doing;'), 
             'back-good': ('good ? 0 : e ? e : KEPT', 'e ? e : good ? 0 : KEPT'), 'back-end': ('c[len] = 0; for', 'for'), 'back-check': ('for (i = 0; i < len; i++) c[i] = new[i]; }      //', '}      //'), 'back-check-said': ("doing[0] == 'c' ? e : ", ''), 'back-step': ('mark_list(list_path, count_on()); doing = at;', 'mark_list(list_path, count_on());'),
             'say-changed': ('if (e == NOT_THERE) {', 'if (0) {'), 'say-gone': ('else if (e == 3) { add("this', 'else if (0) { add("this'), 'say-refused': ('if (e == 4) { add(', 'if (0) { add('), 'say-full': ('else if (e == NOT_MADE) {', 'else if (0) {'), 'say-kept': ('e == KEPT ? "the SD card saved', '0 ? "it'), 'say-leave': ('failed == 1 ? "B Leave', 'failed ? "B Leave'),
             'say-place': ("""if (e == 4) wrong("Can't""", """if (0) wrong("Can't"""), 'say-pick': ('0, path, 0))) card_error("This file", i);', '0, path, 0))) ;'), 'say-outside': ('has((u8 *)path, "/ASSETS/CHEATS/COMMON/")', '1'), 'say-two-lines': ('if (step[set][i] > 15) y -= 6;', 'if (i == 4) y -= 6;')}

# buttons, moving lists, and the pages between
FAULTS |= {'red-never': ('alarm = noted ? colour : 0;', 'alarm = 0;'),
          'red-question': ('u32 colour = !sure;', 'u32 colour = 1;'),
          'page-back': ('cur = cur > seen ? cur - seen : 0;\n    if (k & RIGHT) cur = cur + seen < ncheats', 'cur = cur > ROWS ? cur - ROWS : 0;\n    if (k & RIGHT) cur = cur + seen < ncheats'),
          'last-line': ('line(SMALL_ROWS_SEEN, STR(""), 0); }', '}'),
          'names-full': ('+ 222 ? 33 : NAME', '+ 222 ? NAME : NAME'),
          'long-name': ('#define OFF 4096u', '#define OFF 64u'),
          'dots': ('|| all || whole[at])', '|| all)'),
          'keep-stays': ('leave = looked; find', 'leave = 1; find'),
          'all-asks': ('if (lit) sure = fresh = 1; else', 'if (lit) all = 1; else'),
          'back-lit': ('fresh = 1; lit = count_on(); }', 'fresh = 1; }'),
          'no-wait': ('(in_menu() || (!sure && frame() - changed >= 45))', '0'),
          'quit': ('(in_menu() || (!sure', '((!sure'),
          'save-on-b': ('if (dirty && !all && (!k || leave))', 'if (dirty && !all && !k)'),
          'always-saves': ('if (dirty && !all && (!k || leave))', 'if (!all && (!k || leave))'),
          'all-stays': ('} sure = 0; if (was', '} if (was'),
          'fresh-never': ('if (fresh) { while (not_seen()) { } fresh = held = 0; no_presses(); }', ''),
          'fresh-early': ('if (fresh) { while (not_seen()) { } fresh', 'if (fresh) { fresh'),
          'fresh-list': ('failed = full = sure = 0; fresh = 1;', 'failed = full = sure = 0;'),
          'fresh-games': ('again = was_seen = 0; fresh = 1; rows', 'again = was_seen = 0; rows'),
          'fresh-ask-games': ('sure = fresh = marked[cur];', 'sure = marked[cur];'),
          'fresh-ask': ('if (lit) sure = fresh = 1; else', 'if (lit) sure = 1; else'),
          'fresh-answer-games': ('fresh |= sure; sure = 0;', 'sure = 0;'),
          'fresh-answer': ('if (sure) { fresh = 1; if', 'if (sure) { if'),
          'fresh-help': ('fresh = 1; u32 bad', 'u32 bad'),
          'fresh-id': ('    fresh = 1;\n    for (;;) {', '    for (;;) {'),
          'repeat-early': ('if (drawn) { drawn = 0; since = f; }', ''),
          'repeat-on': ('buttons() != held) {', '0) {'),
          'repeat-fast': ('again_in = 4;', 'again_in = 2;'),
          'repeat-soon': ('again_in = 20;', 'again_in = 12;'),
          'save-deaf': ('if (saving && !said) moves();', ''),
          'save-any': ('next_button(15);', 'next_button(~0u);'),
          'leave-late': ('leave_page(dirty && !failed ? "Saving..." : "Reading..."); fresh = 1;', 'fresh = 1;'),
          'ask-stays': ('if (was && !k && !all) continue;', ''),
          'ask-saves': ('(!sure && frame()', '(frame()'),
          'scroll-lost': (' place_of[HIDDEN] = out;', ''),
          'scroll-way': ('from = up ? 1 : n,', 'from = up ? n : 1,'),
          'scroll-map': ('<< 4 | place_of[i]', '<< 4 | i'),
          'scroll-any': ('(top == was_top + 1 || top + 1 == was_top)', '(top != was_top)'),
          'scroll-seen': ('while (not_seen()) { }              // else', ';              // else'),
          'room-switch': (' || !sw != !narrow[at]', ''),
          
          'help-again': ('while (!((k = keys()) & of)) ;', 'while (!(k = keys())) ;'),
          'help-late': ('title = ""; fresh = 1; leave_page("Reading..."); }', 'title = ""; }'),
          'place-seen': ('switches = 0; seen_now(); while (not_seen()) { }', 'switches = 0;')}

FAULTS |= IN_PLACE
# X was all on or off, with a question, until 0.4.32. room-switch: no page changes the switch of a row that is not the chosen one any more
for f in ['room-switch', 'all-no', 'all-key', 'red-question', 'all-asks', 'all-stays', 'fresh-ask', 'fresh-answer', 'ask-stays', 'ask-saves']: del FAULTS[f]
FAULTS |= {'copy-title': ('return at_copy ? copy_name : list_name;', 'return list_name;'),
           'end-gap': ('if (top + seen > nhits) top', 'if (0) top'),
           'message-stays': ('bar(top, nhits); if (a[0] || noted) notes', 'bar(top, nhits); if (a[0]) notes'),
           'page-by': ('cur = cur + seen < nhits ? cur + seen', 'cur = cur + ROWS < nhits ? cur + ROWS'),
           'limit': ('if (count_on() > con.max) { on[c]', 'if (count_on() > con.max + 1) { on[c]'),
           'hint': ('if (!unknown[c] && !full) add(on', 'add(on'),
           'button-letter': ("&& s[1] == ' ') { if (*s", '&& s[1] == 1) { if (*s'),
           'button-swapped': ("*s < 'X' ? *s - 'A'", "*s < 'X' ? 'B' - *s"),
           'button-x': ("*s - 'X' + 2", '2'),
           'page-back': ('cur = cur > seen ? cur - seen : 0;\n    if (k & RIGHT) cur = cur + seen < nhits', 'cur = cur > ROWS ? cur - ROWS : 0;\n    if (k & RIGHT) cur = cur + seen < nhits'),
           'no-wait': ('(in_menu() || frame() - changed >= 45)', '0'),
           'quit': ('(in_menu() || frame() - changed', '(frame() - changed'),
           'fresh-list': ('mode = on_page = only_on = 0; fresh = 1;', 'mode = on_page = only_on = 0;'),
           'find-half': ('if (!fresh && press_waits())', 'if (press_waits())'), 'find-case': ('if (upper(*s) == one)', 'if (*s == one)'),
           'find-start': ('for (; *s; s++) if (upper(*s) == one)', 'for (; *s; s += 512) if (upper(*s) == one)'),
           'find-rest': ('while (find[i] && upper(s[i]) == upper(find[i])) i++;', 'while (find[i] && i < 2 && upper(s[i]) == upper(find[i])) i++; if (i == 2) return 1;'),
           'find-delete': ('find[--ntyped] = 0; stale = 2;', 'find[--ntyped] = 0; stale = 1;'),
           'find-narrow': ('if (!stale) stale = 1;', ''),
           'find-none': ('else { find_hits(); if (nhits) to_list(); }', 'else to_list();'),
           'find-on': ('(!only_on || on[c]) && has', 'has'),
           'find-long': ('ntyped < TYPED &&', 'ntyped < 40 &&'),
           'find-space': ("(k & A || (ntyped && find[ntyped - 1] != ' '))", '1'),
           'find-kept': ('ntyped = find[0] = 0; stale = 2; find_hits(); if', 'stale = 2; find_hits(); if'),
           'find-back': ('all_rows(was_on); mode', 'all_rows(0); mode'),
           'find-title': ('ntyped && mode == LIST ? typed', '0 ? typed'),
           'find-count': ('if (nhits != ncheats || ntyped) {', 'if (ntyped) {'),
           'find-title-room': ('- kept; }', '; }'),
           'find-title-old': ('sum_of(s) + sum_of(STR(right)); record(0, s);', 'sum_of(s); record(0, s);'),
           'find-says': ('if (i || nhits) cheat_line', 'if (1) cheat_line'),
           'find-field': ('draw_field(typed);', 'if (new) draw_field(typed);'),
           'find-cursor': ('draw_small(TEXT_X, 11, s) + 1, 2, bar', 'draw_small(TEXT_X, 11, s) + 2, 2, bar'),
           'find-white': ('field = 1; pill(FIELD);', 'pill(FIELD);'),
           'find-bar': ('bar(0, nhits); name_line();', 'bar(0, ncheats); name_line();'),
           'find-done': ('nhits ? "A Type   B Delete   X Space   Y Done"', '1 ? "A Type   B Delete   X Space   Y Done"'),
           'key-shape': ('rows[y] = 0xFFFFF000u >> end &', 'rows[y] = 0xFFFFF000u &'),
           'key-letter': ('<< 24 >> (in - 2)', '<< 24 >> in'),
           'key-old': ('if (row != key_row) draw_keys(row, 12);', ''),
           'key-new': ('draw_keys(key_row, key_at); }\n', '}\n'),
           'key-end': ('key_at + 1u < key_count[key_row] ?', 'key_at + 1u < 10 ?'),
           'key-begin': ('key_at ? key_at - 1 : key_count[key_row] - 1u', 'key_at ? key_at - 1 : 0'),
           'key-want': ('if (k & (LEFT | RIGHT)) key_want = key_at + (key_row == 3);', 'key_want = key_at + (key_row == 3);'),
           'key-under': ('u32 in = key_row == 3; key_at', 'u32 in = 0; key_at'),
           'key-up': ('k & UP ? KEY_ROWS - 1 : 1', '1'),
           'key-place': ('{13, 13, 25, 49}', '{13, 13, 24, 49}'),
           'search-fresh': ('mode = SEARCH; was_on = c; fresh = 1;', 'mode = SEARCH; was_on = c;'),
           'search-leaves': ('mode = LIST; fresh = 1; }\n        else if (k & B)', 'mode = LIST; }\n        else if (k & B)'),
           'search-failed': ('k & Y && failed != 1', 'k & Y'),
           'search-back': ('(ntyped || only_on) && !failed', '0'),
           'search-back-row': ('only_on = 0; all_rows(c); note', 'only_on = 0; all_rows(0); note'),
           'search-wipe': ('on_page = mode; if (new) {', 'on_page = mode; if (0) {'),
           'search-error': ('if (failed && mode != LIST) to_list();', ''),
           'search-news': ('if (mode == LIST) show_cheats(); }', 'show_cheats(); }'),
           'sort-order': ('return x != y ? x > y : a > b;', 'return x != y ? x > y : a < b;'),
           'sort-case': ('do { x = upper(*p++); y = upper(*q++); }', 'do { x = *p++; y = *q++; }'),
           'sort-gap': ('10, 4, 1}', '10, 4, 2}'),
           'sort-off': ('if (sorted) for', 'if (0) for'),
           'sort-sign': ('seen_now(); } if (order_is', '} if (order_is'), 'sort-again': ('if (order_is != sorted) put_in_order();', 'if (sorted) { bottom2("", "Sorting..."); seen_now(); } put_in_order();'), 'sort-stuck': ('    order_is = sorted;', '    order_is = 1;'),
           'sort-late': ('if (order_is != sorted) put_in_order(); stale = 2; find_hits(); if (!nhits) all_rows(c);', 'stale = 2; find_hits(); if (!nhits) all_rows(c);'),
           'sort-next': ('    put_in_order(); all_rows(0); cur = 0;', '    if (!sorted) put_in_order(); all_rows(0); cur = 0;'),
           'on-page': ('mode = on_page = only_on = 0;', 'mode = on_page = 0;'),
           'on-none': ('if (!nhits) { only_on = 0; stale = 2; find_hits(); }', ''),
           'on-grey': ('(lit || only_on ? 0 : GREY_TEXT)', '0'),
           'on-any': ('only_on ^= lit || only_on;', 'only_on ^= 1;'),
           'all-grey': ('(lit || fit ? 0 : GREY_TEXT)', '0'),
           'all-any': ('all = lit ? 1 : fit ? 2 : 0;', 'all = lit ? 1 : 2;'),
           'all-word': ('lit ? "Turn All Cheats Off"', '1 ? "Turn All Cheats Off"'),
           'option-row': ('go_to(c); top = was;', 'cur = 0; top = was;'),
           'option-top': ('go_to(c); top = was;', 'go_to(c);'),
           'option-first': ('mode = OPTIONS; option = 0;', 'mode = OPTIONS;'),
           'option-fresh': ('option = 0; fresh = 1; continue;', 'option = 0; continue;'),
           'option-end': ('option < 2 ? option + 1 : 0', 'option < 2 ? option + 1 : 2'),
           'yellow-list': ('yellow = sorted | only_on |', 'yellow = sorted |'), 'yellow-search': ('(ntyped ? 8 : 0)', '0'), 'yellow-both': ('from = from ? from : x;', 'from = x;'),
           'yellow-rows': ('sorted << 1 | only_on << 2', 'sorted << 2 | only_on << 1'),
           'yellow-end': ('else if (from && !tint) tint', 'else if (from) tint'),
           'code-room': ('if (!room && right[0] && nhits == ncheats && !ntyped)', 'if (0)'),
           'code-search': ('&& nhits == ncheats && !ntyped) title', '&& !ntyped) title')}

COPIES = DIR + 'copies.txt'; ONLY = ['A change in All copies goes to every copy.', 'You can then still change each copy by itself.']; FEW = Console(CONSOLES[2].text.decode().replace('max = 40', 'max = 6')); assert FEW.max == 6
def search(lib, seed):
    """The rows of the cheats against a plain model of them: searched letter by letter, sorted, only those that are on, and all on or off, in any order; every page whole."""
    r = random.Random(seed); con = CONSOLES[2]; n = r.choice((1, 4, 9, 16, 60)) if seed else 700; path = DIR + 'ds/Some Game (USA) [AAAA].cht'; words = ('Max', 'money', 'Infinite', 'HP', '99', 'MAX', 'Shop:', 'a', 'x2', 'pokemon', 'Moon', 'L+R', 'Mo')
    names = [' '.join(r.choice(words) for _ in range(r.choice((1, 2, 3, 9)))) for _ in range(n)]; bad = {i for i in range(n) if r.random() < .1}
    data = ''.join(f'{x}\n0200{i:04X} {"00000001" if i not in bad else "????????"}\n' for i, x in enumerate(names)).encode(); most = con.max - 1       # one for the end
    on, find, sort, only, mode, row, col, want_col, cur, opt, was, dirty, note = set(), '', False, False, 'list', 2, 4, 4, 0, 0, 0, False, ''; full = lambda: sorted(range(n), key=lambda i: (names[i].upper(), i)) if sort else list(range(n))
    look = lambda: [i for i in full() if (not only or i in on) and find.upper() in names[i].upper()]; hits = look(); steps, exp = [('pick', path)], []

    def back(c):
        nonlocal find, only, hits, cur
        find = ''; hits = look()
        if not hits: only = False; hits = look()
        cur = hits.index(c) if c in hits else 0

    def state(): exp.append((mode, list(hits), cur, find, sort, only, frozenset(on), KEYS[row][col], opt, note))
    typing = ''.join(r.choice(('mo', 'max', 'inf', '99', 'x', 'hp', 'q', 'mon m', 'pok')) for _ in range(9))
    for _ in range(r.randint(20, 70)):
        c = hits[cur] if hits else 0
        if mode == 'search':
            goal = typing[len(find)].upper() if r.random() < .9 else 'Q'; way = next(((a, b) for a, k in enumerate(KEYS) for b, x in enumerate(k) if x == goal), None); k = r.random()
            if k < .08: key = Y
            elif k < .2: key = B
            elif k < .25 or not way and k < .9: key = X
            elif k < .3 or not way: key = r.choice((UP, DOWN, LEFT, RIGHT))
            else: key = r.choice((UP, DOWN)) if way[0] != row else A if way[1] == col else RIGHT if way[1] > col else LEFT
        else: key = r.choice((A, B, X, X, Y, DOWN, DOWN, UP, UP, LEFT, RIGHT)) if mode == 'list' else r.choice((A, A, A, B, X, UP, DOWN, DOWN))
        if key == B and mode == 'list' and not find and not only: key = Y
        state(); steps.append(key)
        if mode == 'search':
            if key in (UP, DOWN): row = (row + (1 if key == DOWN else -1)) % 4; col = max(0, min(want_col - (row == 3), len(KEYS[row]) - 1))
            if key in (LEFT, RIGHT): col = (col + (1 if key == RIGHT else -1)) % len(KEYS[row]); want_col = col + (row == 3)
            if key == A and len(find) < 24: find += KEYS[row][col].lower(); hits = look(); cur = 0
            if key == X and find and find[-1] != ' ' and len(find) < 24: find += ' '; hits = look(); cur = 0
            if key in (B, Y) and not find: back(was); mode = 'list'
            elif key == B: find = find[:-1]; hits = look(); cur = 0
            elif key == Y and hits: mode = 'list'        # what was chosen stays, unless something was typed
        elif mode == 'options':
            if key in (UP, DOWN): opt = (opt + (1 if key == DOWN else -1)) % 3
            all_ = key == A and opt == 2 and (bool(on) or 0 < n - len(bad) <= most)
            if key == A and opt == 0: sort = not sort
            if key == A and opt == 1 and (on or only): only = not only
            if key in (B, X) or all_:
                hits = look()
                if not hits: back(c)
                cur = hits.index(c) if c in hits else 0; mode = 'list'
            if all_: on = set() if on else set(range(n)) - bad; note = ''
        elif key == X: mode, opt = 'options', 0
        elif key == Y: mode, was = 'search', c
        elif key == B: only = False; note = ''; back(c)
        elif key == A:
            if c not in bad:
                note = ''; on ^= {c}
                if len(on) > most: on ^= {c}; note = 'Too many cheats on.'
        else:
            note = ''; seen = SOME if c in bad else FULL; cur = (cur + (key == DOWN) - (key == UP)) % len(hits) if key in (UP, DOWN) else max(0, cur - seen) if key == LEFT else min(len(hits) - 1, cur + seen)
        if r.random() < .15: state(); steps.append(WAIT | r.choice((5, 60)))
    state(); steps.append(0); files = {path: data, DIR + 'ds.system': con.text}; card, s, last, _ = run(lib, {}, steps + [WAIT | 60, 0], files)
    got = parse(card.get(con.file), con); assert {c[0] & 0xFFFF for v in got.values() for c in v[0] if c != con.end} == on, ('saved', seed, got, on)
    for q, (x, (mode, hits, cur, find, sort, only, on, key, opt, note)) in enumerate(zip(s[1:], exp)):
        where = (seed, q, mode, find, sort, only); count = f'{len(hits)} of {n}' if find or len(hits) < n else ''; name = 'Some Game (USA)'
        if mode == 'options':
            assert x.line[:5] == ['Options', 'Sort: ' + ('A to Z' if sort else 'Default'), 'Show: ' + ('Only cheats that are on' if only else 'All cheats'), 'Turn All Cheats ' + ('Off' if on else 'On'), ''], (x.line, where)
            assert x.yellow == (False, sort, only, False) and x.pill == opt + 1 and not any(x.switch) and x.grey == 1 | 4 * (not on and not only) | 8 * (not on and not 0 < n - len(bad) <= most) and not x.corner and x.bar[1] == 0, (x.yellow, x.pill, x.grey, where)
            assert x.bottom == ('' if x.grey >> x.pill & 1 else ('A Turn Off   ' if on else 'A Turn On   ') if opt == 2 else 'A Change   ') + 'B Back', (x.bottom, where); continue
        if mode == 'search':
            assert x.typing and x.line[8] == 'Search:  ' + find and x.key == key and x.corner == count and x.line[0] == name, (x.line, x.key, key, x.corner, count, where); seen = 6; top = 0
            assert x.bottom == ('A Type   B Back' if not find else 'A Type   B Delete   X Space' + '   Y Done' * bool(hits)) and not any(x.yellow), (x.bottom, where)
            if not hits: assert x.line[1:7] == ['No cheat with this in its name.'] + [''] * 5 and x.grey == 3; continue
        else:
            c = hits[cur]; seen = SOME if c in bad or note else FULL; assert not x.typing and x.line[0] == ('Search:  ' + find if find else name) and x.corner == count and x.yellow == (sort or only, 0, 0, bool(find)), (x.line[0], x.corner, count, x.yellow, where)
            assert x.right in ('AAAA', 'Saved.', 'Saving...') and x.line[x.pill] == names[c] and (x.note[0] == note or c in bad), (x.right, x.pill, x.note, where)
            assert x.bottom == ('' if c in bad or note else 'A Turn Off   ' if c in on else 'A Turn On   ') + 'X Options   Y Search   B Back', (x.bottom, where)
            top = cur + 1 - x.pill; assert 0 <= top <= max(0, len(hits) - seen), (top, where)
        part = hits[top:top + seen]; assert x.line[1:seen + 1] == [names[i] for i in part] + [''] * (seen - len(part)) and x.switch[1:len(part) + 1] == [3 if i in on else 1 for i in part] and [x.grey >> i + 1 & 1 for i in range(len(part))] == [i in bad for i in part], (x.line, where)
        assert bool(x.bar[1]) == (len(hits) > seen) and x.bar[0] + x.bar[1] <= 22 + 14 * seen, (x.bar, where)


def search_cases(lib):
    """What the random sessions of search() seldom or never come to."""
    con = CONSOLES[2]; sysfile = DIR + 'ds.system'; a, b = DIR + 'ds/First [AAAA].cht', DIR + 'ds/Next [BBBB].cht'; lines = lambda *n: ''.join(f'{x}\n0200{i:04X} 00000001\n' for i, x in enumerate(n)).encode()
    files = {a: lines('Money', 'All items', 'Lives'), b: lines('Zoom', 'Bombs', 'Armor'), sysfile: con.text}; pick, own = ('pick', a), ['First', 'Money', 'All items', 'Lives']
    _, s, last, _ = run(lib, {}, [pick, Y] + [A] * 30 + [0], files); assert last.line[8] == 'Search:  ' + 'g' * 24, last.line[8]           # the line is full
    _, s, last, _ = run(lib, {}, [pick, Y] + [LEFT] * 6 + [RIGHT] * 2 + [0], files); assert ''.join(x.key for x in s[2:]) == 'GFDSALKLA', [x.key for x in s[2:]]        # the ends of a row
    # a save that fails while the user types or is in the options: said in the list, and the search goes on after another try
    bad = lambda k, kind, n: (0, 5 * (kind == WRITE and n is not None))
    for go in ([Y, A], [X]): _, s, last, _ = run(lib, {}, [pick, A] + go + [WAIT | 60, Y, 0], files, None, None, False, False, bad); assert last.note[0].startswith('Not saved: ') and last.line[:4] == own and not last.typing and last.bottom == 'A Turn Off   X Options   B Leave Unsaved', (go, last.line, last.note, last.bottom)
    # the order stays for the next list, only those that are on doesn't
    had, _, _, _ = run(lib, {}, [('pick', b), A, B], files)
    _, s, last, _ = run(lib, had, [pick, A, X, A, DOWN, A, B, WAIT | 60, B, B, ('pick', b), 0], files); assert s[7].line[:3] == ['First', 'Money', ''] and s[7].corner == '1 of 3' and s[9].line[:4] == ['First', 'All items', 'Lives', 'Money'] and s[9].pill == 3 and last.line[:4] == ['Next', 'Armor', 'Bombs', 'Zoom'] and last.switch[3] == 3 and not last.corner, (s[7].line, s[9].line, last.line)
    _, s, last, _ = run(lib, had, [pick, A, X, DOWN, A, B, ('pick', b), 0], files); assert s[6].corner == '1 of 3' and last.line[:4] == ['Next', 'Zoom', 'Bombs', 'Armor'] and not last.corner and not last.yellow[0], (s[6].corner, last.line)      # another list is picked from there
    # sorting a long list takes a while: the press is seen at once, and closing the options again sorts nothing
    n = 300; many = {a: lines(*(f'{(i * 7) % n:03}' for i in range(n))), sysfile: con.text}
    plan = [(3_000_000 + i * 1_500_000, 3_080_000 + i * 1_500_000, k) for i, k in enumerate((A, A, X, A, B, X, B))]
    _, (_, seen), last, _ = run(lib, {GAMES: b'ds/First [AAAA].cht\n'}, [], many, None, None, False, False, None, None, None, (plan, 20, 0)); assert [x[1:] for x in seen if x[1] and 'Sorting' in x[3]] == [('Options', '', 'Sorting...')] and last.line[1:4] == ['000', '001', '002'], ([x[1:] for x in seen], last.line)
    # only those that are on, then none is: a search that is left shows all of them again
    _, s, last, _ = run(lib, {}, [pick, A, X, DOWN, A, B, A, Y, B, 0], files); assert s[7].line[:3] == ['First', 'Money', ''] and s[8].line[1] == 'Money' and last.line[:4] == own and last.pill == 1 and not last.corner and not last.yellow[0], (s[8].line, last.line, last.corner)
    # a long code stands behind the title, but for the number of the cheats
    p = PLAYSTATION; c = DIR + 'playstation/Game [SLUS-00594].cht'; f = {c: b'Money\n80012344 0001\nLives\n80012348 0001\n', DIR + 'playstation.system': p.text}
    _, s, last, _ = run(lib, {}, [('pick', c), A, X, DOWN, A, B, WAIT | 60, 0], f); assert s[1].corner == 'SLUS_005.94' and s[6].corner == '1 of 2' and last.corner == '1 of 2' and last.right == 'Saved.', (s[1].corner, s[6].corner, last.corner)


def copies(lib, seed):
    """A game that is on the card under several names: cheats for one copy, or a change for all of them at once, checked against a table of who has which."""
    r = random.Random(seed); con = FEW if seed % 2 else CONSOLES[2]; path = 'ds/Heart (USA) [IPKE].cht'; other = 'ds/Other [OTHE].cht'; many = r.choice((2, 3, 5, 20)); n = 5; most = con.max // 2
    files = [f'Heart (USA) ({i})' for i in range(many)]; discs = r.random() < .3; files[1] = 'Heart Pok\u00e9 (Hack)'; files[-1] = 'Heart ' + 'with a long name ' * 12 + '(1)'; every = range(1, many + 1)
    text = lambda k: ''.join(f'{k} {i}\n0200{i:04X} 0000000{len(k)}\n' for i in range(n)).encode(); listing = lambda f: f'ds/First [FIRS].cht\n+No\n+Not this\n{path}\n{"".join(("*" if discs and i % 3 == 0 else "+") + x + chr(10) for i, x in enumerate(f))}ds/Last [LAST].cht\n+Nor\n+This\n'.encode()
    lists = {DIR + path: text('Heart'), DIR + other: text('Odd'), DIR + 'ds.system': con.text}; card = {GAMES: f'{path}|+\n{other}|-\n'.encode(), COPIES: listing(files)}
    want = {c: frozenset() for c in every}; code = lambda i: (0x02000000 | i, 5); key = lambda c: named('IPKE', name_sum(files[c - 1].encode())); label = lambda c: ''.join(x if ' ' <= x <= '~' else '??' for x in files[c - 1]) if c else 'All copies'
    both = lambda w: frozenset.intersection(*w.values()); shown = lambda w, c: w[c] if c else both(w)
    def holds(card): return {k: ([c for c in v[0] if c != con.end], v[2]) for k, v in parse(card.get(con.file), con).items()}
    def ought(w):       # one entry for any copy while all have the same on (not with several discs: their codes differ), else one for each that has some
        return {k: ([code(i) for i in sorted(on)], path) for k, on in ([('IPKE', both(w))] if len(set(w.values())) == 1 and not discs else [(key(c), w[c]) for c in every]) if on}
    def page(s, at, w):
        top = [label(c) for c in range(many + 1)].index(s.line[1]); assert s.line[0] == 'Heart (USA)' and s.note == ONLY and s.bottom == 'A Open    B Back' and top + s.pill - 1 == at, (s.line, s.note, s.pill, at)
        on = lambda c: bool(w[c]) if c else all(w.values())
        seen = [(label(top + i), 3 if on(top + i) else 0) if top + i <= many else ('', 0) for i in range(SOME)]; assert list(zip(s.line[1:], s.switch[1:])) == seen, (s.line, s.switch, seen)
    def cheats(s, at, on): assert s.line[0] == (label(at)[:63].rstrip() if at else 'Heart (USA)') and [x == 3 for x in s.switch[1:n + 1]] == [i in on for i in range(n)] and s.right in ('IPKE', 'Saved.'), (s.line, s.switch, on)
    def full(s, at, _): assert s.note == ['Not saved: too many cheats on in one copy.', 'Turn some off there first.'], (s.note, at)
    for turn in range(r.randint(1, 4)):
        before = dict(want); steps = [('pick', DIR + path)] if r.random() < .3 else [A, A]; at = 0; checks = [(len(steps), page, 0, dict(want))]
        for _ in range(r.randint(1, 5)):
            to = r.randint(0, many) if r.random() < (.4 if con is FEW else .7) else 0; d = to - at; steps += [DOWN] * d if d > 0 else [UP] * -d; at = to; checks.append((len(steps), page, at, dict(want)))
            if r.random() < .2: break
            steps.append(A); on = shown(want, at); was = on; checks.append((len(steps), cheats, at, on)); cur = 0
            undo = r.random() < .5; tries = r.randint(0, 1 if undo else 3); fits = lambda new: all(len(x) <= most for x in new.values()); after = lambda: {c: (on if c == at else want[c]) if at else frozenset(i for i in range(n) if (i in on if (i in on) != (i in was) else i in want[c])) for c in every}
            for _ in range(tries):
                i = r.randrange(n)
                if i not in on and len(on) == most: continue
                steps += [DOWN] * ((i - cur) % n) + [A]; cur = i; on ^= {i}
            new = after()
            if fits(new) and r.random() < .3: steps.append(WAIT | 60); checks.append((len(steps), cheats, at, on))      # it is saved while the page stays
            steps.append(B)
            if not fits(new): checks.append((len(steps), full, at, None)); steps += [A, B] if undo else [B]       # it stays as it was: the change is taken back, or left
            else: want = new
            checks.append((len(steps), page, at, dict(want)))
        steps += [B]; card, s, last, _ = run(lib, card, steps + [0], lists)
        for k, look, *more in checks: look(s[k], *more)
        assert holds(card) == ought(want), (holds(card), ought(want), before); assert last.line[:3] == ['Test Handheld', 'Heart (USA)', 'Other'] and last.switch[1] == (3 if any(want.values()) else 0), (last.line, last.switch)
        assert card[GAMES] == f'{path}|+\n{other}|-\n'.encode() and card[COPIES] == listing(files)
    if r.random() < .4: card, _, last, _ = run(lib, card, [A, X, X, 0] if any(want.values()) else [0], lists); want = {c: frozenset() for c in every}; assert holds(card) == {}, 'all of them off'
    if any(want.values()) and r.random() < .5:      # another copy came, and one has another name: what is for any copy counts for them too
        files[0] = 'Heart renamed'; files.append('Heart new'); every = range(1, many + 2); rest = both(want) if len(set(want.values())) == 1 and not discs else frozenset(); want = {**want, 1: rest, many + 1: rest}; many += 1; i = r.randrange(n); card = {**card, COPIES: listing(files)}
        on = want[many] ^ {i}; now, s, _, _ = run(lib, card, [A, A] + [DOWN] * many + [A] + [DOWN] * i + [A, B, B, 0], lists); page(s[2], 0, want)
        if len(on) <= most: want = {**want, many: on}; page(s[2 + many + 1 + i + 2], many, want); assert holds(now) == ought(want), (holds(now), ought(want)); card = now
    # one copy is left: the choices of all of them, or of one, are for the game; what was for another copy is gone at the first look
    card = {**card, GAMES: f'{path}|-\n{other}|-\n'.encode()}; del card[COPIES]; now, s, _, _ = run(lib, card, [A, A, B, 0], lists); got = holds(now); had = {tuple(code(i) for i in sorted(x)) for x in want.values() if x}
    assert s[2].line[0] == 'Heart (USA)' and s[2].note[0] == '' and s[2].line[1].startswith('Heart 0') and set(got) == ({'IPKE'} if had else set()) and (not had or tuple(got['IPKE'][0]) in had), (got, want)
    if seed: return
    for bad, said in ((None, "Can't open copies.txt"), ):       # the card can't be read there: nothing changes
        now, s, last, _ = run(lib, {GAMES: f'{path}|+\n'.encode()}, [A, A, 0], {**lists, COPIES: bad}); assert last.pill == 15 and any('copies.txt' in x for x in last.line + last.note) and con.file not in now, (last.line, last.note)
    now, s, last, _ = run(lib, {GAMES: f'{path}|+\n'.encode()}, [A, A, 0], lists); assert last.line[1].startswith('Heart 0'), 'without the file: the list itself'
    now, s, last, _ = run(lib, {GAMES: f'{path}|+\n'.encode(), COPIES: listing(files[:1])}, [A, A, 0], lists); assert last.line[1].startswith('Heart 0'), 'one copy: the list itself'
    # another list for the same code had cheats on: they are no choice for these copies, and go when one is made. And the next game has nothing to do with copies.
    second = 'ds/Second [IPKE].cht'; lists[DIR + second] = text('Second'); fresh = {GAMES: f'{path}|+\n{other}|-\n'.encode(), COPIES: listing(files)}; every = range(1, many + 1); none = {c: frozenset() for c in every}
    now, s, _, _ = run(lib, fresh, [('pick', DIR + second), A, B, 0], lists); assert holds(now) == {'IPKE': ([(0x02000000, 6)], second)}; now[GAMES] = fresh[GAMES]
    now, s, _, _ = run(lib, now, [('pick', DIR + path), DOWN, A, A, B, B, DOWN, A, A, B, 0], lists); page(s[1], 0, none); page(s[5], 1, {**none, 1: {0}}); cheats2 = holds(now)
    assert cheats2 == {key(1): ([code(0)], path), 'OTHE': ([(0x02000000, 3)], other)} and s[8].line[:2] == ['Other', 'Odd 0'], (cheats2, s[8].line)
    # a game with several discs, and then one without: that one's choice for all copies has no name
    two = f'{path}\n*{files[0]}\n+{files[1]}\n{other}\n+Odd 1\n+Odd 2\n'.encode(); now, _, _, _ = run(lib, {GAMES: f'{path}|+\n{other}|+\n'.encode(), COPIES: two}, [A, A, A, A, B, B, DOWN, A, A, A, B, B, 0], lists)
    assert holds(now) == {key(1): ([code(0)], path), key(2): ([code(0)], path), 'OTHE': ([(0x02000000, 3)], other)}, holds(now)
    # a change for all that is too much for the second copy, and is taken back: the first copy doesn't keep it
    now, s, _, _ = run(lib, fresh, [A, A, DOWN, DOWN, A] + [DOWN, A] * 3 + [B, UP, UP, A, A, B, A, B, B, 0], {**lists, DIR + 'ds.system': FEW.text}); full(s[17], 0, None); assert holds(now) == {key(2): ([code(i) for i in (1, 2, 3)], path)}, holds(now)


def build(out, fault=None, wait=False):
    text = (FW / 'cheats.c').read_text()
    if wait: a = 'busy_page(); leave = new_list;'; assert text.count(a) == 1; text = text.replace(a, 'busy_page(); while (!keys()) ; leave = new_list;')      # stays at Reading... for a button
    text = text.replace('#include "screen.h"', (FW / 'screen.h').read_text())
    if fault:
        for a, b in zip(FAULTS[fault][::2], FAULTS[fault][1::2]):
            if text.count(a) != 1: raise SystemExit(f'fault {fault} is not in the program')
            text = text.replace(a, b)
    src = out / f'{fault}.c'; src.write_text(text); lib = out / f'{fault}{wait}.so'
    subprocess.run(['cc', '-DHOST', '-O1', '-g', '-fPIC', '-shared', '-fsanitize=bounds,shift', '-fsanitize-undefined-trap-on-error', '-Wall', '-Wno-unused-function', f'-I{FW}', '-o', lib, src], check=True)
    return lib


def fast_steps(lib):
    """Presses that waited, one step of the list each within one picture: no line is drawn where the screen still has another one (run asserts it)."""
    a = DIR + 'ds/Alpha [AAAA].cht'; lists = {a: b''.join(b'A %d\n0200%04X 00000001\n' % (i, i) for i in range(40)), DIR + 'ds.system': CONSOLES[2].text}; at = 6_000_000
    for back in (DOWN, UP):
        plan = [(3_000_000, 3_003_000, A), (4_500_000, 4_503_000, A)] + [(at + 1000 * i, at + 1000 * i + 500, DOWN) for i in range(30)] + [(at + 1_000_000 + 1000 * i, at + 1_000_500 + 1000 * i, back) for i in range(5 if back == DOWN else 28)]
        _, _, last, _ = run(lib, {GAMES: b'ds/Alpha [AAAA].cht\n'}, [], lists, None, None, False, False, None, None, None, (plan, 20, 0)); assert last.line[last.pill] == ('A 35' if back == DOWN else 'A 2'), ('a step lost', last.line, last.pill)


def suite(lib, rounds, jobs):
    search_cases(lib); fast_steps(lib); foreign(lib); trouble(lib); in_place(lib, min(rounds, 60)); [copies(lib, s) for s in range(min(rounds, 60))]; [search(lib, s) for s in range(min(rounds, 60))]
    for check, n in ((presses, rounds), (one_round, rounds), (presses, 4 * rounds)):
        with ThreadPoolExecutor(jobs) as ex:
            try: list(ex.map(lambda s: check(lib, s), range(n)))
            except BaseException: ex.shutdown(cancel_futures=True); raise


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--rounds', type=int, default=300); ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--faults', default=','.join(FAULTS))
    a = ap.parse_args(); bad = 0
    with tempfile.TemporaryDirectory() as d:
        reading(build(Path(d), None, True)); suite(build(Path(d)), a.rounds, a.jobs); print(f'lists, sessions, cut card, foreign files: {a.rounds} rounds, 0 wrong')
        text = (FW / 'cheats.c').read_text().replace('#include "screen.h"', (FW / 'screen.h').read_text()); old = [f for f in FAULTS if any(text.count(a) != 1 for a in FAULTS[f][::2])]
        if old: raise SystemExit(f'not in the program any more: {old}')
        for f in filter(None, a.faults.split(',')):
            try: reading(build(Path(d), f, True)); suite(build(Path(d), f), min(a.rounds, 120), a.jobs); print(f'fault {f}: NOT CAUGHT', flush=True); bad = 1
            except (AssertionError, struct.error, ValueError, KeyError, IndexError, StopIteration) as e: print(f'fault {f}: caught ({str(e)[:70]})', flush=True)
    print('FAIL' if bad else 'PASS'); return bad


if __name__ == '__main__':
    multiprocessing.set_start_method('fork'); sys.exit(main())
