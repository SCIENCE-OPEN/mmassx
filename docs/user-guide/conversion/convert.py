"""Draft conversion of the mMass 5.5.0 User's Guide PDF to LaTeX.

Writes, into OUT:
  chapters/pNNN.tex   one draft file per page (to be merged and cleaned by hand)
  icons/iXXXX.png     small images (toolbar icons, note/tip marks), with alpha
  figures/pNNN-K.pdf  each figure as a vector crop of the page (screenshot
                      plus the callout labels drawn over it)
  report.txt          what was found on each page
"""
import hashlib
import os
import re
import sys

import pymupdf

PDF, OUT = sys.argv[1], sys.argv[2]
doc = pymupdf.open(PDF)
for d in ("chapters", "icons", "figures"):
    os.makedirs(os.path.join(OUT, d), exist_ok=True)

ICON_MAX = 24          # points; larger images are figures
HEADER_Y, FOOTER_Y = 60, 780

TEX_ESC = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#',
           '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}


def esc(t):
    t = ''.join(TEX_ESC.get(c, c) for c in t)
    for a, b in (('→', r'$\rightarrow$'), ('ﬁ', 'fi'), ('ﬂ', 'fl'), ('≤', r'$\le$'), ('≥', r'$\ge$'),
                 ('±', r'\textpm{}'), ('×', r'\texttimes{}')):
        t = t.replace(a, b)
    return t


def style(span):
    f = span["font"].split('+')[-1]
    c = f'{span["color"]:06x}'
    size = round(span["size"])
    if 'AmericanTypewriter' in f:
        return 'chapter'
    if 'GillSans' in f:
        return 'menu'
    if 'Monaco' in f:
        return 'code'
    if 'ZapfDingbats' in f:
        return 'arrow'
    if 'Helvetica' in f and size <= 7:
        return 'callout'
    if 'Helvetica' in f:
        return 'caption'
    if 'Bold' in f and c == '00bcf2':
        return 'task'
    if 'BoldItal' in f and size == 12:
        return 'subsection'
    if 'Bold' in f and size == 14:
        return 'section'
    if 'BoldItal' in f:
        return 'bolditalic'
    if 'Bold' in f:
        return 'bold'
    if 'Italic' in f and c == 'e55340':
        return 'note'
    if c == '021eaa':
        return 'link'
    if 'Italic' in f:
        return 'italic'
    return 'plain'


INLINE = {'menu': r'\mmmenu{%s}', 'code': r'\mmcode{%s}', 'italic': r'\mmname{%s}',
          'bold': r'\textbf{%s}', 'bolditalic': r'\textbf{\textit{%s}}',
          'note': '%s', 'link': r'\mmlink{%s}'}

icon_names = {}


def save_icon(xref):
    """Extract an image with its soft mask, deduplicated by content."""
    if xref in icon_names:
        return icon_names[xref]
    pix = pymupdf.Pixmap(doc, xref)
    smask = doc.xref_get_key(xref, "SMask")
    if smask[0] == 'xref':
        mask = pymupdf.Pixmap(doc, int(smask[1].split()[0]))
        pix = pymupdf.Pixmap(pix, mask)
    if pix.colorspace and pix.colorspace.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    data = pix.tobytes("png")
    name = 'i' + hashlib.sha256(data).hexdigest()[:10]
    path = os.path.join(OUT, 'icons', name + '.png')
    if not os.path.exists(path):
        open(path, 'wb').write(data)
    icon_names[xref] = name
    return name


TIP_ICON, NOTE_ICON, CODE_ICON = save_icon(149), save_icon(151), save_icon(146)
GUTTER = {TIP_ICON, NOTE_ICON, CODE_ICON}
report = open(os.path.join(OUT, 'report.txt'), 'w')

for pno in range(4, doc.page_count):      # pages 1-4: title and contents
    page = doc[pno]
    n = pno + 1
    images = [i for i in page.get_image_info(xrefs=True) if i['xref']]
    icons, figs = [], []
    for im in images:
        r = pymupdf.Rect(im['bbox'])
        (icons if max(r.width, r.height) <= ICON_MAX else figs).append((r, im['xref']))

    d = page.get_text("dict")
    lines = []      # (bbox, [(style, text, bbox)])
    callouts = []
    for b in d["blocks"]:
        for l in b.get("lines", []):
            spans = [(style(s), s["text"], pymupdf.Rect(s["bbox"])) for s in l["spans"] if s["text"]]
            if not spans:
                continue
            lb = pymupdf.Rect(l["bbox"])
            if lb.y1 < HEADER_Y or lb.y0 > FOOTER_Y:
                continue
            if all(s[0] == 'callout' for s in spans):
                callouts.append(lb)
                continue
            lines.append((lb, spans))

    # figures: crop the screenshot together with the callouts and arrows
    # drawn around it, as vector PDF
    drawings = [pymupdf.Rect(dr['rect']) for dr in page.get_drawings()]
    fig_items = []
    # one figure may be made of several images that touch (title bar, panel)
    groups = [pymupdf.Rect(r) for r, _ in figs]
    merged = True
    while merged:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if groups[i].intersects(groups[j] + (-6, -6, 6, 6)):
                    groups[i] = groups[i] | groups[j]
                    del groups[j]
                    merged = True
                    break
            if merged:
                break
    groups.sort(key=lambda g: g.y0)
    for k, r in enumerate(groups, 1):
        clip = pymupdf.Rect(r)
        grown = True
        while grown:
            grown = False
            for c in callouts + [dr for dr in drawings if dr.width < 300 and dr.height < 300]:
                if c.intersects(clip + (-30, -12, 30, 12)) and not clip.contains(c):
                    clip |= c
                    grown = True
        clip = clip + (-2, -2, 2, 2)
        # copy the page, blank every image outside the crop, then crop, so
        # the figure carries only its own screenshot
        out = pymupdf.open()
        out.insert_pdf(doc, from_page=pno, to_page=pno)
        p2 = out[0]
        for img in p2.get_images(full=True):
            x = img[0]
            rects = p2.get_image_rects(x)
            if not any(rr.intersects(clip) for rr in rects):
                p2.delete_image(x)
        # remove the page's text outside the crop, so its fonts drop out
        W, H = p2.rect.width, p2.rect.height
        for rr in (pymupdf.Rect(0, 0, W, clip.y0), pymupdf.Rect(0, clip.y1, W, H),
                   pymupdf.Rect(0, clip.y0, clip.x0, clip.y1), pymupdf.Rect(clip.x1, clip.y0, W, clip.y1)):
            if not rr.is_empty:
                p2.add_redact_annot(rr)
        p2.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        p2.clean_contents()
        p2.set_cropbox(clip)
        fname = f'p{n:03d}-{k}'
        out.subset_fonts()
        out.save(os.path.join(OUT, 'figures', fname + '.pdf'), garbage=4, deflate=True, clean=True)
        width_frac = min(1.0, clip.width / 428.0)
        fig_items.append((clip.y0, ('figure', fname, round(width_frac, 2), clip)))

    # drop text lines that sit inside a figure crop (callout labels)
    lines = [(lb, sp) for lb, sp in lines
             if not any(f[1][3].contains(lb) for f in fig_items)]

    # place icons: in a text line (inline), or at the left margin (note/tip mark)
    marks = []
    for r, xref in icons:
        name = save_icon(xref)
        host = None
        for lb, sp in ([] if name in GUTTER else lines):
            if lb.y0 - 3 <= (r.y0 + r.y1) / 2 <= lb.y1 + 3 and r.x1 > lb.x0 - 20:
                host = sp
                break
        if host is not None:
            host.append(('icon', name, r))
        else:
            marks.append((r.y0, ('mark', name, r)))

    # Version History labels (ADDED, FIXED, ...): vector boxes, by fill colour
    LABELS = {(0.22, 0.71, 0.29): 'added', (0.74, 0.12, 0.18): 'fixed',
              (0.11, 0.46, 0.74): 'improved', (0.98, 0.69, 0.25): 'changed'}
    for dr in page.get_drawings():
        rr = pymupdf.Rect(dr['rect'])
        kind = LABELS.get(tuple(round(x, 2) for x in dr.get('fill') or ()))
        if kind and 20 < rr.width < 45 and 5 < rr.height < 12:
            for lb, sp in lines:
                if lb.y0 - 3 <= (rr.y0 + rr.y1) / 2 <= lb.y1 + 3:
                    sp.append(('label', kind, rr))
                    break

    # group lines (and inline icons) into visual rows, left to right
    rows = []
    for lb, sp in sorted(lines, key=lambda x: x[0].y0):
        cy = (lb.y0 + lb.y1) / 2
        for row in rows:
            if abs(row['cy'] - cy) < 4:
                row['spans'] += sp
                row['bbox'] |= lb
                break
        else:
            rows.append({'cy': cy, 'bbox': pymupdf.Rect(lb), 'spans': list(sp)})
    for row in rows:
        row['spans'].sort(key=lambda s: s[2].x0)
        row['kinds'] = {k for k, _, _ in row['spans'] if k not in ('icon', 'arrow', 'label')}
        row['arrow'] = any(k == 'arrow' for k, _, _ in row['spans'])
        row['bullet'] = row['spans'][0][1].strip() == '\u2022'
        if row['bullet']:
            row['spans'] = row['spans'][1:]
        row['label'] = None
        if row['spans'] and row['spans'][0][0] == 'label':
            row['label'] = row['spans'][0][1]
            row['spans'] = row['spans'][1:]
        row['x'] = min((s[2].x0 for s in row['spans'] if s[0] != 'arrow'), default=row['bbox'].x0)

    def render(spans):
        out = ''
        for kind, text, _ in spans:
            if kind == 'icon':
                out += f'\\mmicon{{{text}}}'
            elif kind == 'arrow':
                continue
            elif kind in INLINE:
                t = esc(text)
                out += INLINE[kind] % t if t.strip() else t
            else:
                out += esc(text)
        for m in ('mmmenu', 'mmcode', 'mmname'):
            out = out.replace('}\\' + m + '{', '').replace('} \\' + m + '{', ' ')
        out = re.sub(r'\s+', ' ', out).strip()
        # menu paths: File -> New as one \mmmenu{File \mmto New}
        prev = None
        while prev != out:
            prev = out
            out = re.sub(r'\\mmmenu\{([^{}]*?)\s*\}\s*\$\\rightarrow\$\s*\\mmmenu\{\s*([^{}]*)\}',
                         r'\\mmmenu{\1 \\mmto \2}', out)
        return out

    items = [(r['bbox'].y0, ('row', r)) for r in rows] + fig_items + marks
    items.sort(key=lambda it: it[0])

    tex = [f'% ---- page {n} ----']
    para = []          # (kind, text) of the open block
    block = None       # 'p', 'item', 'task', 'note', 'tip', 'code'
    last_y = None

    def flush():
        global para, block
        if not para:
            block = None
            return
        text = ' '.join(para)
        if block == 'item':
            tex.append(f'\\item {text}')
        elif block == 'taskbody':
            tex.append('\\begin{mmtaskbody}' + text + '\\end{mmtaskbody}')
        elif block in ('note', 'tip'):
            tex.append(f'\\begin{{mm{block}}}{text}\\end{{mm{block}}}')
        elif block == 'code':
            tex.append('\\begin{mmcodeblock}' + '\\\\\n'.join(para) + '\\end{mmcodeblock}')
        else:
            tex.append(text)
        tex.append('')
        para, block = [], None

    in_list = False
    pending_mark = None
    for _, it in items:
        if it[0] == 'figure':
            flush()
            if in_list:
                tex.append(f'\\end{{{in_list}}}'); in_list = False
            tex.append(f'\\mmfigure{{{it[2]}}}{{figures/{it[1]}}}')
            last_y = it[3].y1
            continue
        if it[0] == 'mark':
            flush()
            pending_mark = it[1]
            if it[1] not in GUTTER:
                tex.append(f'\\mmmark{{{it[1]}}}')
                pending_mark = None
            continue
        r = it[1]
        k = r['kinds']
        text = render(r['spans'])
        gap = (r['bbox'].y0 - last_y) if last_y is not None else 99
        last_y = r['bbox'].y1
        heading = None
        if 'chapter' in k:
            heading = f'\\chapter{{{re.sub(r"^[0-9.]+ *", "", text)}}}'
        elif 'section' in k:
            heading = f'\\section{{{re.sub(r"^[0-9.]+ *", "", text)}}}'
        elif 'subsection' in k:
            m = re.match(r'^(Version [0-9.]+) *\((.*)\)$', text)
            heading = (f'\\mmversion{{{m.group(1)}}}{{{m.group(2)}}}' if m
                       else f'\\subsection*{{{text}}}')
        if heading:
            flush()
            if in_list:
                tex.append(f'\\end{{{in_list}}}'); in_list = False
            tex.append(heading); tex.append('')
            continue
        if r['arrow'] or 'task' in k:
            flush()
            if in_list:
                tex.append(f'\\end{{{in_list}}}'); in_list = False
            tex.append(f'\\mmtask{{{text}}}')
            block = 'taskbody'
            continue
        if k == {'caption'}:
            flush()
            tex.append(f'\\mmcaption{{{text}}}'); tex.append('')
            continue
        if 'note' in k or (pending_mark == TIP_ICON) or (block == 'tip' and gap < 8 and r['x'] > 95):
            kind = 'note' if 'note' in k else 'tip'
            if block != kind or pending_mark:
                flush(); block = kind
            tex_mark = pending_mark
            pending_mark = None
            para.append(text)
            continue
        if k == {'code'}:
            if block != 'code' or gap > 8:
                flush(); block = 'code'
            para.append(re.sub(r'\\mmcode\{(.*)\}', r'\1', text))
            continue
        if r['bullet'] or r['label']:
            flush()
            want = 'mmchanges' if r['label'] else 'itemize'
            if in_list and in_list != want:
                tex.append(f'\\end{{{in_list}}}'); in_list = False
            if not in_list:
                tex.append(f'\\begin{{{want}}}'); in_list = want
            block = 'item'
            para.append(f'[\\mmlabel{{{r["label"]}}}] ' + text if r['label'] else text)
            continue
        # continuation or new paragraph
        if block == 'taskbody' and r['x'] > 95 and gap < 8:
            para.append(text); continue
        if block == 'item' and r['x'] > 95 and gap < 8:
            para.append(text); continue
        if block in ('p', None) and gap < 8 and para:
            para.append(text); continue
        flush()
        if in_list and r['x'] < 95:
            tex.append(f'\\end{{{in_list}}}'); in_list = False
        block = 'taskbody' if r['x'] > 95 and tex and tex[-1].startswith('\\mmtask') else 'p'
        para.append(text)
    flush()
    if in_list:
        tex.append(f'\\end{{{in_list}}}')
    open(os.path.join(OUT, 'chapters', f'p{n:03d}.tex'), 'w').write('\n'.join(tex) + '\n')
    report.write(f'page {n}: {len(lines)} lines, {len(figs)} figures, {len(icons)} icons, {len(marks)} marks\n')

import shutil
shutil.copy(os.path.join(OUT, 'icons', TIP_ICON + '.png'), os.path.join(OUT, 'icons', 'tip.png'))
shutil.copy(os.path.join(OUT, 'icons', NOTE_ICON + '.png'), os.path.join(OUT, 'icons', 'note.png'))
shutil.copy(os.path.join(OUT, 'icons', CODE_ICON + '.png'), os.path.join(OUT, 'icons', 'code.png'))
logo = pymupdf.Pixmap(doc, 8)
logo = pymupdf.Pixmap(logo, pymupdf.Pixmap(doc, int(doc.xref_get_key(8, 'SMask')[1].split()[0])))
open(os.path.join(OUT, 'figures', 'logo.png'), 'wb').write(logo.tobytes('png'))
print(len(set(icon_names.values())), 'distinct icons')
