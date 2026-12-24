#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""font.py [--check]: fw/font.h, the letters the program draws, drawn for this core.

small  SMALL: 7-pixel capitals
large  LARGE: 14-pixel capitals, lines of two points

A letter is its rows from the top, the leftmost pixel in the highest bit; the baseline is under row 16 (large) or 6 (small)."""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / 'fw/font.h'
LARGE_ROWS, LARGE_BASE, SMALL_ROWS, SMALL_BASE = 21, 17, 9, 7
# five bits a row, from the top; rows 8 and 9 are under the baseline. Empty columns at the right are cut off.
SMALL = {k: [int(x, 32) for x in v] for k, v in (l.split() for l in '''
! g g g g g 0 g 0 0
" k k 0 0 0 0 0 0 0
# a a v a v a a 0 0
$ 4 f k e 5 u 4 0 0
% o p 2 4 8 j 3 0 0
& c i k 8 l i d 0 0
' g g 0 0 0 0 0 0 0
( 4 8 8 8 8 8 4 0 0
) g 8 8 8 8 8 g 0 0
* 0 4 l e l 4 0 0 0
+ 0 4 4 v 4 4 0 0 0
, 0 0 0 0 0 8 8 g 0
- 0 0 0 s 0 0 0 0 0
. 0 0 0 0 0 0 g 0 0
/ 1 1 2 4 8 g g 0 0
0 e h h h h h e 0 0
1 8 o 8 8 8 8 s 0 0
2 e h 1 2 4 8 v 0 0
3 e h 1 6 1 h e 0 0
4 2 6 a i v 2 2 0 0
5 v g u 1 1 h e 0 0
6 6 8 g u h h e 0 0
7 v 1 2 4 4 8 8 0 0
8 e h h e h h e 0 0
9 e h h f 1 2 c 0 0
: 0 0 g 0 0 0 g 0 0
; 0 0 8 0 0 8 8 g 0
< 2 4 8 g 8 4 2 0 0
= 0 0 u 0 u 0 0 0 0
> g 8 4 2 4 8 g 0 0
? e h 1 2 4 0 4 0 0
@ e h n l n g e 0 0
A 4 a h h v h h 0 0
B u h h u h h u 0 0
C e h g g g h e 0 0
D u h h h h h u 0 0
E v g g u g g v 0 0
F v g g u g g g 0 0
G e h g n h h f 0 0
H h h h v h h h 0 0
I g g g g g g g 0 0
J 1 1 1 1 1 h e 0 0
K h i k o k i h 0 0
L g g g g g g v 0 0
M h r l l h h h 0 0
N h p p l j j h 0 0
O e h h h h h e 0 0
P u h h u g g g 0 0
Q e h h h l i d 0 0
R u h h u k i h 0 0
S e h g e 1 h e 0 0
T v 4 4 4 4 4 4 0 0
U h h h h h h e 0 0
V h h h h a a 4 0 0
W h h h l l r h 0 0
X h h a 4 a h h 0 0
Y h h a 4 4 4 4 0 0
Z v 1 2 4 8 g v 0 0
[ o g g g g g o 0 0
\\ g g 8 4 2 1 1 0 0
] o 8 8 8 8 8 o 0 0
^ 4 a h 0 0 0 0 0 0
_ 0 0 0 0 0 0 v 0 0
` g 8 0 0 0 0 0 0 0
a 0 0 c 2 e i e 0 0
b g g s i i i s 0 0
c 0 0 c i g i c 0 0
d 2 2 e i i i e 0 0
e 0 0 c i u g e 0 0
f c g o g g g g 0 0
g 0 0 e i i i e 2 c
h g g s i i i i 0 0
i g 0 g g g g g 0 0
j 8 0 8 8 8 8 8 8 g
k g g i k o k i 0 0
l g g g g g g g 0 0
m 0 0 q l l l l 0 0
n 0 0 s i i i i 0 0
o 0 0 c i i i c 0 0
p 0 0 s i i i s g g
q 0 0 e i i i e 2 2
r 0 0 k o g g g 0 0
s 0 0 e g c 2 s 0 0
t g g o g g g 8 0 0
u 0 0 i i i i e 0 0
v 0 0 h h a a 4 0 0
w 0 0 h l l l a 0 0
x 0 0 h a 4 a h 0 0
y 0 0 i i i i e 2 c
z 0 0 u 2 4 8 u 0 0
{ 4 8 8 g 8 8 4 0 0
| g g g g g g g g 0
} g 8 8 4 8 8 g 0 0
~ 0 0 0 9 m 0 0 0 0
'''.strip().splitlines() for l in [l.split(' ', 1)[0] + ' ' + l.split(' ', 1)[1].replace(' ', '')])}

# The large letters, by parts, from the top of the capitals (row 0; the baseline is under row 13). x,y,x,y: a filled box, both corners in it.
# n@y:xxxx  a slant from row y down, n points thick: its left edge in every row.
LARGE = {l.split()[0]: l.split()[1:] for l in r'''
! 0,0,1,9 0,12,1,13
" 0,0,1,4 4,0,5,4
# 2,1,3,12 7,1,8,12 0,4,10,5 0,8,10,9
$ 1,1,8,2 0,2,1,6 1,6,8,7 8,7,9,11 1,11,8,12 8,2,9,3 0,10,1,11 4,0,5,13
% 0,1,2,3 2@0:77665544332211 7,10,9,12
& 2,0,5,0 1,1,2,3 5,1,6,3 2,4,5,4 2,5,4,5 1,6,4,6 0,7,1,11 3@7:345 8,7,9,8 6,9,8,11 1,12,8,12 2,13,5,13 7,13,9,13
' 0,0,1,4
( 2,0,3,1 1,1,2,3 0,3,1,12 1,12,2,14 2,14,3,15
) 0,0,1,1 1,1,2,3 2,3,3,12 1,12,2,14 0,14,1,15
* 3,0,4,6 2@1:012 2@1:654 2@4:10 2@4:56 2,3,5,3
+ 3,4,4,11 0,7,7,8
, 1,11,2,13 0,14,1,15
- 0,7,5,8
. 0,12,1,13
/ 2@0:55544332211000
0 1,0,7,1 0,1,1,12 7,1,8,12 1,12,7,13
1 3,0,4,13 1,1,3,2 0,2,1,3
2 1,0,7,1 0,1,1,3 7,1,8,5 3@6:654321 0,12,8,13
3 1,0,7,1 0,1,1,3 7,1,8,5 3,6,7,7 7,8,8,12 1,12,7,13 0,10,1,12
4 6,0,7,13 2@0:554332110 0,9,8,10
5 0,0,8,1 0,0,1,6 0,5,7,6 7,6,8,12 1,12,7,13 0,10,1,12
6 1,0,7,1 0,1,1,12 7,1,8,3 1,6,7,7 7,7,8,12 1,12,7,13
7 0,0,8,1 2@2:776655443333
8 1,0,7,1 0,1,1,5 7,1,8,5 1,6,7,7 0,8,1,12 7,8,8,12 1,12,7,13
9 1,0,7,1 0,1,1,6 7,1,8,12 1,6,7,7 1,12,7,13 0,10,1,12
: 0,5,1,6 0,12,1,13
; 1,5,2,6 1,11,2,13 0,14,1,15
< 3@4:4321001234
= 0,5,7,6 0,9,7,10
> 3@4:0123443210
? 1,0,7,1 0,1,1,3 7,1,8,5 3@6:54 3,8,4,9 3,12,4,13
@ 1,1,10,2 0,2,1,12 10,2,11,9 1,12,9,13 4,5,8,6 3,6,4,8 4,8,10,9 7,5,8,9
A 2@0:44333222111000 2@0:44555666777888 0,9,9,10
B 0,0,1,13 0,0,7,1 7,1,8,5 0,6,8,7 8,7,9,12 0,12,8,13
C 1,0,8,1 0,1,1,12 8,1,9,3 8,10,9,12 1,12,8,13
D 0,0,1,13 0,0,8,1 8,1,9,12 0,12,8,13
E 0,0,1,13 0,0,8,1 0,6,7,7 0,12,8,13
F 0,0,1,13 0,0,8,1 0,6,7,7
G 1,0,8,1 0,1,1,12 8,1,9,3 5,7,9,8 8,7,9,12 1,12,8,13
H 0,0,1,13 8,0,9,13 0,6,9,7
I 0,0,1,13
J 6,0,7,12 0,9,1,12 1,12,6,13
K 0,0,1,13 3@0:76543211234567
L 0,0,1,13 0,12,8,13
M 0,0,1,13 10,0,11,13 2@1:1234 2@1:9876 5,5,6,6
N 0,0,1,13 8,0,9,13 2@0:00122344566788
O 1,0,8,1 0,1,1,12 8,1,9,12 1,12,8,13
P 0,0,1,13 0,0,8,1 8,1,9,6 0,7,8,8
Q 1,0,8,1 0,1,1,12 8,1,9,12 1,12,8,13 3@9:4567 8,13,9,13
R 0,0,1,13 0,0,8,1 8,1,9,5 0,6,8,7 3@8:234567
S 2,0,7,0 1,1,8,1 0,2,1,4 8,2,9,3 0,5,2,5 1,6,6,6 3,7,8,7 7,8,9,8 8,9,9,11 0,10,1,11 1,12,8,12 2,13,7,13
T 0,0,9,1 4,0,5,13
U 0,0,1,12 8,0,9,12 1,12,8,13
V 2@0:00011122233344 2@0:88877766655544
W 0,0,1,12 5,4,6,12 10,0,11,12 1,12,10,13
X 2@0:00112344321100 2@0:88776544567788
Y 2@0:0011234 2@0:8877654 4,7,5,13
Z 0,0,9,1 3@2:7665432110 0,12,9,13
[ 0,0,1,15 0,0,3,1 0,14,3,15
\ 2@0:00011223344555
] 2,0,3,15 0,0,3,1 0,14,3,15
^ 2@0:3210 2@0:3456
_ 0,14,9,15
` 2@0:0012
a 1,4,6,5 6,5,7,13 1,8,7,9 0,9,1,12 1,12,7,13
b 0,0,1,13 0,4,6,5 6,5,7,12 0,12,6,13
c 1,4,6,5 0,5,1,12 6,5,7,6 6,11,7,12 1,12,6,13
d 6,0,7,13 1,4,7,5 0,5,1,12 1,12,7,13
e 1,4,6,5 0,5,1,12 6,5,7,9 0,8,7,9 1,12,6,13
f 2,0,5,1 1,1,2,13 0,4,5,5
g 1,4,7,5 0,5,1,12 6,4,7,16 1,12,7,13 1,16,6,17
h 0,0,1,13 0,4,6,5 6,5,7,13
i 0,0,1,1 0,4,1,13
j 2,0,3,1 2,4,3,16 0,16,2,17
k 0,0,1,13 3@4:5432112345
l 0,0,1,13
m 0,4,1,13 0,4,10,5 5,5,6,13 10,5,11,13
n 0,4,1,13 0,4,6,5 6,5,7,13
o 1,4,6,5 0,5,1,12 6,5,7,12 1,12,6,13
p 0,4,1,17 0,4,6,5 6,5,7,12 0,12,6,13
q 6,4,7,17 1,4,7,5 0,5,1,12 1,12,7,13
r 0,4,1,13 0,4,5,5
s 1,4,6,5 0,5,1,6 6,5,7,6 0,7,2,7 1,8,5,8 2,9,6,9 5,10,7,10 6,11,7,12 0,11,1,12 1,12,6,13
t 1,1,2,12 0,4,5,5 2,12,5,13
u 0,4,1,12 6,4,7,13 1,12,7,13
v 2@4:0011122233 2@4:6655544433
w 0,4,1,12 5,4,6,12 10,4,11,12 1,12,10,13
x 2@4:0012332100 2@4:6654334566
y 0,4,1,12 6,4,7,16 1,12,7,13 1,16,6,17
z 0,4,7,5 3@6:543210 0,12,7,13
{ 2,0,4,1 1,1,2,6 0,7,1,8 1,9,2,14 2,14,4,15
| 0,0,1,16
} 0,0,2,1 2,1,3,6 3,7,4,8 2,9,3,14 0,14,2,15
~ 1,6,3,7 0,7,1,8 3,7,5,8 6,8,8,9 8,7,9,8
'''.strip().splitlines()}

GAP = '\x7f'                                                          # one empty column, to line texts up


def small():
    """{character: (step, rows)}"""
    out = {' ': (3, [0] * SMALL_ROWS), GAP: (1, [0] * SMALL_ROWS)}
    for c, r in SMALL.items():
        assert len(r) == SMALL_ROWS, c; m = 0
        for x in r: m |= x
        out[c] = (6 - (m & -m).bit_length() + 1, r)                     # its width and one empty column
    return out


def buttons():
    """The buttons A, B, X and Y as the Pocket shows them: a white disc of 11 points with the small letter in black, as rows."""
    disc = [(1 << w) - 1 << (11 - w) // 2 for w in (5, 7, 9, 11, 11, 11, 11, 11, 9, 7, 5)]
    return {c: [d & ~(SMALL[c][y - 2] << 3 if 2 <= y < 9 else 0) for y, d in enumerate(disc)] for c in 'ABXY'}


def large():
    """{character: (step, rows)}"""
    out = {' ': (6, [0] * LARGE_ROWS), GAP: (1, [0] * LARGE_ROWS)}
    for c, parts in LARGE.items():
        ink = set()
        for p in parts:
            if '@' in p:
                thick, rest = p.split('@'); top, lefts = rest.split(':'); ink |= {(int(x) + k, int(top) + y) for y, x in enumerate(lefts) for k in range(int(thick))}
            else: x0, y0, x1, y1 = map(int, p.split(',')); ink |= {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
        out[c] = (max(x for x, _ in ink) + 3, [sum(1 << 31 - x for x, yy in ink if yy == y - LARGE_BASE + 14) for y in range(LARGE_ROWS)])
    return out


def read_large():
    """The large letters as they are in fw/font.h (--check says whether the file is current)."""
    t = OUT.read_text(); steps = [int(x) for x in re.search(r'large_step\[96\] = {([^}]*)}', t)[1].split(',')]
    rows = re.findall(r'{([^{}]*)}', t[t.index('large_font[96]'):t.index('small_font[96]')])
    assert len(steps) == len(rows) == 96
    return {chr(32 + i): (steps[i], [int(x, 16) for x in r.split(',')]) for i, r in enumerate(rows)}


def text():
    l, s, a = large(), small(), [chr(i) for i in range(32, 128)]
    row = lambda v: ','.join(f'0x{x:X}' if x else '0' for x in v)
    return ('// Generated by scripts/font.py. The letters are drawn for this project.\n'
            f'#define LARGE_ROWS {LARGE_ROWS}u\n#define LARGE_BASE {LARGE_BASE}u\n#define SMALL_ROWS {SMALL_ROWS}u\n#define SMALL_BASE {SMALL_BASE}u\n'
            'static const u8 large_step[96] = {' + ','.join(str(l[c][0]) for c in a) + '};\nstatic const u8 small_step[96] = {' + ','.join(str(s[c][0]) for c in a) + '};\n'
            'static const u32 large_font[96][LARGE_ROWS] = {\n' + ',\n'.join('{' + row(l[c][1]) + '}' for c in a) + '};\n'
            'static const u8 small_font[96][SMALL_ROWS] = {\n' + ',\n'.join('{' + row(x << 3 for x in s[c][1]) + '}' for c in a) + '};\n'
            'static const u32 button_font[4][11] = {' + ', '.join('{' + row(x << 21 for x in r) + '}' for r in buttons().values()) + '};    // A, B, X, Y\n')


if __name__ == '__main__':
    if '--check' in sys.argv: assert OUT.read_text() == text(), 'fw/font.h is not current: run scripts/font.py'; print('font current')
    else: OUT.write_text(text()); print(OUT.relative_to(ROOT), OUT.stat().st_size)
