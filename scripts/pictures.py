#!/usr/bin/env python3
"""Every page of the program as a picture, a step at a time, for people to look at: pictures.py OUT_DIR (needs Pillow).

Each picture is three times the page's 267 x 240 points, as on the Pocket (its screen is 1600 x 1440), under the button that led to it."""
import sys, tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import check_program as c

A, B, X, UP, DOWN = c.A, c.B, c.X, c.UP, c.DOWN; P = c.DIR + 'playstation/'; WAIT = c.WAIT | 60
MML = P + 'Mega Man Legends test [SLUS-00603].cht'
SPYRO = P + 'Spyro [SLUS-01467].cht'; ID = P + 'Custom cheat list.cht'
LISTS = {MML: next((c.REPO / 'samples/playstation').glob('*.cht')).read_bytes(), SPYRO: b'All gems\n80012344 0001\nInfinite lives\n80012348 0002\n', ID: b'Money\n80012344 0001\n',
         P + 'photo.cht': b'\x89PNG\n\x00\x01', P + 'Big.cht': ('[SLUS_000.01]\nEverything\n' + '80012344 0001\n' * 29 + 'Lives\n80012348 0001\n8001234C 0001\n').encode(), c.DIR + 'loose.cht': b'Money\n80012344 0001\n',
         c.DIR + 'Sega/a.cht': b'Money\n80012344 0001\n', c.DIR + 'playstation.system': c.PLAYSTATION.text, P + 'Odd.cht': b'[SLUS_000.02]\nFill this in\n80012344 ????\nOther\n80012348 0001\n'}
REV0, REV1 = (P + f'Spyro - Year of the Dragon (USA){v} [SLUS-01467].cht' for v in ('', ' (Rev 1)'))
LISTS |= {REV0: b'; game = Spyro - Year of the Dragon (USA)\nAll gems\n80012344 0001\n', REV1: b'; game = Spyro - Year of the Dragon (USA) (Rev 1)\nAll gems\n80012348 0001\n',
          P + 'x.cht': b'Money\n80012344 0001\n', c.DIR + 'How to add cheats.cht': (c.REPO / 'support/How to add cheats.cht').read_bytes()}
GBC, GBN = (c.DIR + f'gbc/{n} (USA).cht' for n in ('Adventure', 'No switches'))      # no console file: its core reads the lists
LISTS |= {GBC: ''.join(f'cheat{i}_desc = "{n}"\ncheat{i}_code = "{k}"\ncheat{i}_enable = {e}\n\n' for i, (n, k, e) in enumerate((('Infinite hearts', '010CAAC6', 'true'), ('All keys', '01FF16D0', 'false'), ('Walk through walls', '002-46F-E69+3E1-23B', 'false')))).encode(),
          GBN: b'cheat0_desc = "Infinite hearts"\ncheat0_code = "010CAAC6"\n'}
OUT = '/Assets/gbc/common/Adventure (USA).cht'; LISTS[OUT] = LISTS[GBC]
GAMES = {GBC: LISTS[GBC], GBN: LISTS[GBN], c.GAMES: b'gbc/|Game Boy Color\ngbc/Adventure (USA).cht|*GBC\ngbc/No switches (USA).cht|-GBC\nplaystation/Spyro [SLUS-01467].cht|-\n'}
pick = lambda f: ('pick', f); BUSY = ('busy', 0)
PATHS = [   # name, steps, card, cut, no folder, texts per step
    ('1 no cheats on the card yet', [WAIT], {}, None, False), ('1b platforms, games, a list', [WAIT, A, A, WAIT, B, B], 'games', None, False), ('2 pick a list, two on, one off, back', [pick(MML), A, WAIT, BUSY, DOWN, A, A, WAIT, B], {}, None, False),
    ('3 the same list again', [pick(MML), B], 'mml', None, False), ('4 a second game, its platform', [pick(SPYRO), A, B, UP, A, B, X, X, X, X], 'mml', None, False),
    ('5 a long list, to its end', [pick(MML), DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, DOWN], 'mml', None, False),
    ('6a a long name, a cheat that cannot run', [pick(MML), DOWN, DOWN, c.WAIT | 200, DOWN], {}, None, False), ('6b a value left open', [pick(P + 'Odd.cht'), DOWN], {}, None, False), ('6c not a list', [pick(P + 'photo.cht')], {}, None, False),
    ('6k how to add cheats', [pick(c.DIR + 'How to add cheats.cht'), A], {}, None, False), ('6m the console file has a mistake', [pick(P + 'x.cht')], {}, None, False), ('6n two versions of a game', [pick(REV0), A, pick(REV1), A, B], {}, None, False),
    ('6d wrong folder', [pick(c.DIR + 'loose.cht')], {}, None, False), ('6f too many codes', [pick(P + 'Big.cht'), A, DOWN, A], {}, None, False),
    ('6g the save fails', [pick(SPYRO), A, WAIT, B], {}, None, True), ('6h the file is not ours', [pick(SPYRO)], {c.PLAYSTATION.file: b'something else, not a cheat file at all'}, None, False),
    ('6i the list has no game code', [pick(ID), UP, c.RIGHT, UP, A, A, B], {}, None, False), ('6j the list is gone', [pick(SPYRO), B, UP, A, B], 'mml', None, False),
    ('7a a core that reads the lists', [WAIT, A, A, DOWN, A, WAIT, B], GAMES, None, False), ('7b no switches', [pick(GBN), A], GAMES, None, False), ('7c all off', [WAIT, A, X, X], GAMES, None, False), ('7d outside the Cheats folder', [pick(OUT)], GAMES, None, False),
    ('7e a list that cannot be saved', [pick(GBC), DOWN, A, WAIT], GAMES, 0, False)]
BUTTON = {A: 'A', B: 'B', X: 'X', UP: 'Up', DOWN: 'Down', c.RIGHT: 'Right', c.START: 'Start'}


def said(s):
    if isinstance(s, tuple): return 'picked: ' + s[1].rsplit('/', 1)[1] if s[0] == 'pick' else 'while it saves'
    return f'{(s & 0xFFFFFF) / 60:.0f} s later' if s >> 30 else BUTTON[s]


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); all_ = []
    with tempfile.TemporaryDirectory() as d:
        lib = c.build(Path(d)); mml, _, _, _ = c.run(lib, {}, [pick(MML), A, DOWN, A, B], LISTS)
        for name, steps, card, cut, no_folder in PATHS:
            lists = {k: v for k, v in LISTS.items() if not (name.startswith('6j') and k == MML)}
            if name.startswith('6m'): lists[c.DIR + 'playstation.system'] = b'nonsense'
            if card == 'games': card = {c.GAMES: '\n'.join(k[len(c.DIR):] for k in sorted(LISTS) if k.endswith('.cht') and k.startswith(P)).encode()}
            _, s, last, _ = c.run(lib, mml if card == 'mml' else card, steps, lists, cut, None, False, no_folder)
            s.append(last); label = ['start'] + [said(x) for x in steps]
            sheet = Image.new('RGB', (len(s) * 821, 760), (60, 60, 60)); draw = ImageDraw.Draw(sheet)
            for i, (page, t) in enumerate(zip(s, label)):
                im = Image.frombytes('RGB', (800, 720), b''.join({192: b'\xc0\0\0', 64: b'\0\x50\xc0'}.get(v, bytes([v]) * 3) for v in c.pixels(page))); im.save(out / f'{name} - {i} {t.replace(":", "")}.png'); sheet.paste(im, (i * 821, 40)); draw.text((i * 821 + 6, 8), t, (255, 255, 255), font_size=24)
            sheet.save(out / f'{name}.png'); all_.append((name, sheet))
    return all_


if __name__ == '__main__': main()
