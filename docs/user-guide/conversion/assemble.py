"""Merge the per-page drafts into one LaTeX file per chapter."""
import glob, os, re, shutil, sys
draft, dest = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(dest, 'chapters'), exist_ok=True)
for d in ('icons', 'figures'):
    if os.path.exists(os.path.join(dest, d)):
        shutil.rmtree(os.path.join(dest, d))
    shutil.copytree(os.path.join(draft, d), os.path.join(dest, d))
chapters = []
for f in sorted(glob.glob(os.path.join(draft, 'chapters', 'p*.tex'))):
    for line in open(f):
        m = re.match(r'\\chapter\{(.*)\}', line)
        if m:
            chapters.append([m.group(1), []])
        if chapters:
            chapters[-1][1].append(line)
names = []
for i, (title, lines) in enumerate(chapters, 1):
    slug = re.sub(r'[^a-z0-9]+', '-', re.sub(r'\\[a-z]+', '', title).lower()).strip('-')
    name = f'{i:02d}-{slug}'
    open(os.path.join(dest, 'chapters', name + '.tex'), 'w').write(''.join(lines))
    names.append(name)
open(os.path.join(dest, 'chapters', 'list.tex'), 'w').write(''.join(f'\\include{{chapters/{n}}}\n' for n in names))
print('\n'.join(names))
