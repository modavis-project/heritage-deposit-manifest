"""Rebuild the Unicode 16 path-equivalence table for the standalone Go reader."""

from pathlib import Path
import unicodedata as u

if u.unidata_version != '16.0.0':
    raise SystemExit('Use Python with unicodedata 16.0.0.')

def sequence(value):
    return ' '.join(f'{ord(c):X}' for c in value)

rows = ['# Unicode 16.0.0 canonical decomposition, combining class, full case folding']
for ordinal in range(0x110000):
    char = chr(ordinal)
    # Hangul names are normalized algorithmically by the Go reader.
    decomposition = '' if 0xAC00 <= ordinal <= 0xD7A3 else u.normalize('NFD', char)
    folded = char.casefold()
    combining = u.combining(char)
    decomposition = '' if decomposition == char else decomposition
    folded = '' if folded == char else folded
    if combining or decomposition or folded:
        rows.append(f'{ordinal:X}\t{sequence(decomposition)}\t{combining}\t{sequence(folded)}')
Path(__file__).with_name('path-equivalence.tsv').write_text('\n'.join(rows)+'\n',encoding='ascii')
