"""Add a real structure tree to the pdfTeX résumé without changing what is drawn.

    python3 -m venv /tmp/venv && /tmp/venv/bin/pip install pikepdf
    /tmp/venv/bin/python scripts/tag-resume.py untagged.pdf public/resume.pdf [spoken.txt]

There is no .tex source in the repo, so this tags the PDF pdfTeX produced. Only
marked-content operators (BDC/BMC/EMC) are inserted, and the contact-line TJ is split
into consecutive TJ operators at the link boundaries (the text matrix carries across, so
it draws the same). The section rules are marked as artifacts. Each marked run gets an
/ActualText with real word spaces, because pdfTeX draws spaces as kerns.

Tree: Document > H1 (name), P (contact, three Links), then per section H2, with P rows
(summary, skills, education), H3 entry headings and L > LI > Lbl + LBody bullets. The
five link annotations get /StructParent, an OBJR in their Link element and /Contents.

The script asserts the layout it expects; if the résumé changes, re-check the output:
pdfinfo (Tagged: yes), pdfinfo -struct-text, and pdftoppm renders before and after.
"""
import sys, warnings, pikepdf
from pikepdf import Name, Dictionary, Array, String, Operator

src, dst = sys.argv[1], sys.argv[2]
pdf = pikepdf.open(src)
page = pdf.pages[0]
pg = page.obj
ops = pikepdf.parse_content_stream(page)

def text_of(arr):
    return ''.join(bytes(x).decode('latin1') for x in arr if isinstance(x, String))

# ---- structure element helpers
root_kids = []
parent_tree_mcids = []  # index = MCID -> struct elem

def elem(S, parent, **extra):
    d = Dictionary(Type=Name.StructElem, S=Name('/' + S), P=parent, Pg=pg, K=Array())
    for k, v in extra.items():
        d[Name('/' + k)] = v
    return pdf.make_indirect(d)

struct_root = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot))
doc = elem('Document', struct_root)
doc_kids = doc.K

def add(parent, S, **extra):
    e = elem(S, parent, **extra)
    parent.K.append(e)
    return e

def mcid_for(e):
    n = len(parent_tree_mcids)
    parent_tree_mcids.append(e)
    e.K.append(n)
    return n

# ---- annotations by URI
annots = {}
for a in pg.Annots:
    annots[str(a.A.URI)] = a
link_order = []  # (struct elem, annot)

def link_elem(parent, uri, alt):
    a = annots[uri]
    e = add(parent, 'Link')
    link_order.append((e, a, alt))
    return e

out = []
import re
def tounicode(font):
    m = {}
    cmap = font.ToUnicode.read_bytes().decode('latin1')
    for block in re.findall(r'beginbfchar(.*?)endbfchar', cmap, re.S):
        for a, b in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', block):
            m[int(a, 16)] = bytes.fromhex(b).decode('utf-16-be')
    for block in re.findall(r'beginbfrange(.*?)endbfrange', cmap, re.S):
        for a, b, c in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', block):
            base = int(c, 16)
            for k in range(int(a, 16), int(b, 16) + 1):
                m[k] = chr(base + k - int(a, 16))
    return m
cmaps = {str(k): tounicode(f) for k, f in page.Resources.Font.items()}

def spoken(arr, fontname):
    # pdfTeX draws word spaces as kerns; any kern wider than ~0.15 em is a word break
    s = ''
    for x in arr:
        if isinstance(x, String):
            s += ''.join(cmaps[fontname][b] for b in bytes(x))
        elif float(x) <= -150 and not s.endswith(' '):
            s += ' '
    return s

props = {}   # MCID -> property dict (ActualText filled in at the end)
def bdc(tag, mcid):
    d = Dictionary(MCID=mcid)
    props[mcid] = d
    out.append(([Name('/' + tag), d], Operator('BDC')))
    pending.append(mcid)
pending = []
said = {}
def emc():
    tj = out[-1][0][0]
    said[pending.pop()] = spoken(tj, font[0])
    out.append(([], Operator('EMC')))

font = None
section = None
cur = None          # current container for F53 text (P / H3 / LBody)
cur_list = None
in_rule = False
seen_h1 = False
contact_done = False

for operands, op in ops:
    o = str(op)
    if o == 'q' and not in_rule:
        # the only graphics outside BT/ET are the section rules
        out.append(([Name.Artifact], Operator('BMC')))
        in_rule = True
    if o == 'Tf':
        font = (str(operands[0]), round(float(operands[1]), 2))
    if o != 'TJ':
        out.append((operands, op))
        if o == 'Q' and in_rule:
            out.append(([], Operator('EMC'))); in_rule = False
        continue

    arr = operands[0]
    txt = text_of(arr)
    name, size = font

    if name == '/F53' and size > 20:                     # name
        e = add(doc, 'H1'); bdc('H1', mcid_for(e)); out.append((operands, op)); emc()
        seen_h1 = True
        continue

    if seen_h1 and not contact_done:                     # contact line with three links
        contact_done = True
        p = add(doc, 'P')
        segs = [('antonyperez0@yahoo.com', 'mailto:antonyperez0@yahoo.com', 'Email antonyperez0@yahoo.com'),
                ('|+1(408)722-6599|', None, None),
                ('github.com/AntonyPerez0', 'https://github.com/AntonyPerez0', 'GitHub profile github.com/AntonyPerez0'),
                ('|', None, None),
                ('linkedin.com/in/antonyperez-swe', 'https://www.linkedin.com/in/antonyperez-swe', 'LinkedIn profile linkedin.com/in/antonyperez-swe')]
        items = list(arr)
        pos = 0
        for target, uri, alt in segs:
            chunk, acc = [], ''
            while acc != target:
                x = items[pos]; pos += 1
                chunk.append(x)
                if isinstance(x, String):
                    acc += bytes(x).decode('latin1')
                    assert target.startswith(acc), (target, acc)
            owner = link_elem(p, uri, alt) if uri else p
            bdc(str(owner.S)[1:], mcid_for(owner))
            out.append(([Array(chunk)], Operator('TJ'))); emc()
        assert pos == len(items), 'contact line not fully consumed'
        continue

    if name == '/F55' and size > 11:                     # section heading
        section = txt
        cur_list = None
        e = add(doc, 'H2'); bdc('H2', mcid_for(e)); out.append((operands, op)); emc()
        cur = add(doc, 'P') if section == 'ProfessionalSummary' else None
        continue

    if name == '/F55':                                   # row label / entry heading
        if section in ('Skills', 'Education'):
            cur = add(doc, 'P')
        else:
            cur_list = None
            cur = add(doc, 'H3')
        bdc(str(cur.S)[1:], mcid_for(cur)); out.append((operands, op)); emc()
        continue

    if name == '/F51':                                   # bullet
        if cur_list is None:
            cur_list = add(doc, 'L', A=Dictionary(O=Name.List, ListNumbering=Name.Disc))
        li = add(cur_list, 'LI')
        lbl = add(li, 'Lbl')
        bdc('Lbl', mcid_for(lbl)); out.append((operands, op)); emc()
        cur = add(li, 'LBody')
        continue

    # body text (F53 9.96)
    assert cur is not None, txt
    if txt in ('sortieprep.com', 'antonyperez.com'):
        lk = link_elem(cur, 'https://' + txt, f'{txt} website')
        bdc('Link', mcid_for(lk))
    else:
        bdc(str(cur.S)[1:], mcid_for(cur))
    out.append((operands, op)); emc()

assert not in_rule and not pending
# ActualText: the words with real spaces, plus a space where a line wraps inside one element
def first_text(k):
    if isinstance(k, int):
        return said[int(k)]
    if '/S' in k:                                        # a child struct element (a Link)
        return first_text(k.K[0])
    return None                                          # an OBJR: no text of its own

for mcid, e in enumerate(parent_tree_mcids):
    kids = list(e.K)
    idx = next(i for i, k in enumerate(kids) if isinstance(k, int) and int(k) == mcid)
    t = said[mcid]
    nxt = first_text(kids[idx + 1]) if idx + 1 < len(kids) else None
    if nxt is not None and not t.endswith(' ') and not nxt.startswith(' '):
        t += ' '
    props[mcid].ActualText = String(t)
if len(sys.argv) > 3:
    with open(sys.argv[3], 'w') as fh:
        fh.write('\n'.join(str(props[i].ActualText) for i in range(len(parent_tree_mcids))))
assert len(link_order) == len(pg.Annots) == 5, len(link_order)

# ---- links: OBJR + StructParent, and alternate descriptions
nums = Array([0, Array(parent_tree_mcids)])
for i, (e, a, alt) in enumerate(link_order, start=1):
    e.K.append(Dictionary(Type=Name.OBJR, Obj=a, Pg=pg))
    a.StructParent = i
    a.Contents = String(alt)
    nums.extend([i, e])

struct_root.K = doc
struct_root.ParentTree = pdf.make_indirect(Dictionary(Nums=nums))
struct_root.ParentTreeNextKey = len(link_order) + 1
pdf.Root.StructTreeRoot = struct_root
pdf.Root.MarkInfo = Dictionary(Marked=True)
pg.StructParents = 0
pg.Tabs = Name.S

page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))

# XMP metadata mirroring the Info dictionary (title, dates, producer). No PDF/UA claim is
# made: the machine checks pass, but nobody has done the human review that claim needs.
with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as meta:
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')          # /Trapped and /PTEX.Fullbanner have no XMP field
        meta.load_from_docinfo(pdf.docinfo)
    if not str(pdf.docinfo.get('/Author', '')):
        del meta['dc:creator']                   # the résumé has an empty /Author
pdf.save(dst, deterministic_id=True, linearize=True, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
print('mcids', len(parent_tree_mcids))
