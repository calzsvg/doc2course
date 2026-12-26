#!/usr/bin/env python3
"""Build the textbook of a job (`p2v book <job>`).

    p2v book <job> --init            make <jobs>/<job>/book/ from templates/book
    p2v book <job>                   draft: build/book/{book.pdf, book.html, sheet_NN.jpg, pages/page-NNN.jpg, layout.json, sections.json}
    p2v book <job> --chapters ch02   the same with only these chapters (quick look while writing)
    p2v book <job> --reader-edition  build/book/reader/ for the test reader: the text without solutions and markers, page images,
                                     the reader's profile; solutions.md apart (`p2v verify <job> --book --reader` makes it)
    p2v book <job> --publish         final copy: next to a local source PDF, otherwise in the books folder;
                                     refused unless the check is clean and VERIFY_BOOK.md ends with PASS. --html adds the HTML file
    p2v book <job> --publish --split one PDF per chapter instead of the whole book, each with its own cover, contents, solutions, glossary
                                     and sources (build/book/parts/<chapter>/); without --publish: only build them. --chapters limits it

Order: figures.py -> HTML (bookmd.py) -> PDF (book_pdf.mjs, headless Chromium) twice: the second pass has the page numbers
of the table of contents, which are only known after the first.
"""
import json, os, re, shutil, subprocess, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookmd import BookError, Html, lecture_links, load, read_json, take_marks  # noqa: E402
from check_book import reader_problem  # noqa: E402
from p2v_paths import BOOKS, JOBS, ROOT  # noqa: E402

def init(J):
    B = os.path.join(J, 'book'); tpl = os.path.join(ROOT, 'templates', 'book')
    if os.path.exists(os.path.join(B, 'book.json')): sys.exit(f'{B} exists already')
    shutil.copytree(tpl, B, dirs_exist_ok=True)
    if read_json(os.path.join(J, 'paper', 'meta.json'), {}).get('source') == 'topic':
        with open(os.path.join(B, 'inventory.json'), 'w') as f: f.write('{ "topics": [] }\n')
    print(f'created {B}: fill book.json (reader_profile first), inventory.json, terms.json')

def page_numbers(pdf):
    """{element id: page number} from the PDF's named destinations (every table-of-contents link makes one)."""
    from pypdf import PdfReader
    r = PdfReader(pdf); return {k.lstrip('/'): r.get_destination_page_number(v) + 1 for k, v in r.named_destinations.items()}, len(r.pages)

def unquote(d):
    from urllib.parse import unquote as u
    return {u(re.sub(r'#([0-9A-Fa-f]{2})', r'%\1', k)): v for k, v in d.items()} | d if sys.version_info >= (3, 9) else d

def sheets(pdf, out_dir, starts):
    """Contact sheets (3 x 2 pages), one readable image per page (pages/page-NNN.jpg) and a list of nearly empty pages.
    starts: pages that begin a chapter (the page before one may end early, but not after a line or two)."""
    import pypdfium2 as pdfium
    from PIL import Image
    for f in os.listdir(out_dir):
        if re.match(r'sheet_\d+\.jpg$', f): os.remove(os.path.join(out_dir, f))
    doc = pdfium.PdfDocument(pdf); n, cols, rows, W = len(doc), 3, 2, 660; empty, ims, slivers = [], [], []
    PD = os.path.join(out_dir, 'pages'); shutil.rmtree(PD, ignore_errors=True); os.makedirs(PD)
    for i in range(n):
        big = doc[i].render(scale=1000 / doc[i].get_width()).to_pil().convert('RGB'); big.save(os.path.join(PD, f'page-{i + 1:03d}.jpg'), quality=82)
        im = big.resize((W, round(big.height * W / big.width)), Image.LANCZOS); ims.append(im); H = im.height
        g = im.convert('L').crop((0, int(H * .075), W, int(H * .925))).point(lambda v: 255 if v < 215 else 0); bb = g.getbbox()
        fill = (bb[3] / g.height) if bb else 0
        if i > 1 and fill < (.14 if (i + 2) in starts or i + 1 == n else .6): empty.append((i + 1, fill))     # after cover and contents
        # a sliver at the very end of the page: the overflowing top of a formula that starts the next page (dark ink only, so no table borders)
        d = big.convert('L').crop((0, int(big.height * .075), big.width, int(big.height * .938))).point(lambda v: 255 if v < 190 else 0); bb = d.getbbox()
        if bb and bb[3] > d.height * .98:
            ink = [y for y in range(max(0, bb[3] - 150), bb[3]) if d.crop((0, y, d.width, y + 1)).getbbox()]; k = len(ink) - 1
            while k > 0 and ink[k - 1] == ink[k] - 1: k -= 1
            if len(ink) - k <= 4 and (k == 0 or ink[k] - ink[k - 1] > 6): slivers.append(i + 1)
        if len(ims) == cols * rows or i == n - 1:
            S = Image.new('RGB', (W * cols + 10 * (cols - 1), H * rows + 10 * (rows - 1)), '#888')
            for k, m in enumerate(ims): S.paste(m, (k % cols * (W + 10), k // cols * (H + 10)))
            S.save(os.path.join(out_dir, f'sheet_{i // (cols * rows) + 1:02d}.jpg'), quality=82); ims = []
    return n, empty, slivers

def build(job, only=None, part=False, draw=True):
    """part: a finished PDF of the one chapter in `only`, in its own folder (the numbers stay those of the whole book).
    draw=False: the figures were drawn a moment ago (drawing them again would make the build of the whole book look out of date)."""
    J = os.path.join(JOBS, job); B, out = os.path.join(J, 'book'), os.path.join(J, 'build', 'book', *(['parts', only[0]] if part else [])); os.makedirs(out, exist_ok=True)
    book = load(J, only); book['part'] = part; pr = reader_problem(book['meta'])
    if pr: sys.exit(f'p2v book: {pr}')
    for f in ['figures.py'] + [f'figures_{c["id"]}.py' for c in book['chapters'] if not c.get('hidden')]:      # chapters written side by side keep their figures apart
        if not draw or not os.path.exists(os.path.join(B, f)): continue
        r = subprocess.run([sys.executable, f], cwd=B, env={**os.environ, 'PYTHONPATH': os.path.join(ROOT, 'scripts'), 'PYTHONDONTWRITEBYTECODE': '1'}, capture_output=True, text=True)
        if r.returncode: sys.exit(f'book/{f} failed:\n{r.stderr[-2000:]}')
    links = lecture_links(book, JOBS); css = open(os.path.join(ROOT, 'engine', 'book.css'), encoding='utf-8').read()
    suffix = '_draft' if only and not part else ''; pdf, html, lay = (os.path.join(out, f) for f in (f'book{suffix}.pdf', f'book{suffix}.html', f'layout{suffix}.json'))
    pages, src, problems = {}, os.path.join(out, 'book.src.html'), []
    for k in range(4):
        h = Html(book, links, pages); doc = h.document(css); problems = [['FAIL', 'text', e] for e in dict.fromkeys(h.errors)]
        with open(src, 'w', encoding='utf-8') as f: f.write(doc)
        r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'book_pdf.mjs'), src, html, pdf, lay])
        if r.returncode: sys.exit(r.returncode)
        new, total = page_numbers(pdf); new = unquote(new)
        if new == pages: break
        pages = new
    os.remove(src)
    starts = {pages[c['id']] for c in book['chapters'] if c['id'] in pages} | {pages[x] for x in ('answers', 'glossary', 'lectures', 'sources') if x in pages}
    total, empty, slivers = sheets(pdf, out, starts)
    problems += read_json(lay)['problems'] + [['WARN', f'page {p}', f'page is only {f:.0%} full: ' + ('shorten the chapter or let its last lines move up' if f < .14 else 'move or resize the block after it')] for p, f in empty]
    problems += [['WARN', f'page {p}', 'the last line of the page is a sliver of the next page: see the bottom of the page image'] for p in slivers]
    secs = [{'id': c['id'], 'num': str(c['num'] or ''), 'title': c['title'], 'chapter': c['id'], 'page': pages.get(c['id'])} for c in book['chapters']]
    secs += [{'id': s['anchor'], 'num': s['num'], 'title': s['title'], 'chapter': s['chapter'], 'page': pages.get(s['anchor'])} for c in book['chapters'] for s in c['sections']]
    with open(lay, 'w', encoding='utf-8') as f: json.dump({'pages': total, 'problems': problems, **({'chapters': only} if only else {})}, f, ensure_ascii=False, indent=1)
    if not only:   # the lecture reads this to show the matching section number on screen (engine/main.js)
        with open(os.path.join(out, 'sections.json'), 'w', encoding='utf-8') as f: json.dump({'label': book['labels']['section'], 'title': book['meta'].get('title', ''), 'sections': {s['id']: s for s in secs}}, f, ensure_ascii=False, indent=1)
    for p in problems: print(f'{p[0]:5} {p[1]:12} {p[2]}')
    print(f'{total} pages -> {pdf}\nlook at every {out}/sheet_*.jpg; layout: ' + (f'{len(problems)} problem(s)' if problems else 'ok'))
    return book, pdf, html

def reader_edition(J, book, pdf, only=None):
    """What a test reader may see. Solutions, sources, claims and the lecture mapping stay out of it."""
    D = os.path.dirname(pdf); R = os.path.join(D, 'reader'); shutil.rmtree(R, ignore_errors=True); os.makedirs(R)
    m = book['meta']; sol = []
    with open(os.path.join(R, 'profile.json'), 'w', encoding='utf-8') as f:
        json.dump({k: m.get(k) for k in ('title', 'lang', 'reader', 'reader_profile', 'level_sample')}, f, ensure_ascii=False, indent=1)
    for c in book['chapters']:
        if not c['written'] or (only and c['id'] not in only): continue
        out, depth, q = [], 0, 0
        for l in open(os.path.join(book['dir'], c['id'] + '.md'), encoding='utf-8').read().split('\n'):
            opens, closes = re.match(r'\s*:::\s*([A-Za-z]+)', l), re.match(r'\s*:::\s*$', l)
            if opens and opens.group(1).lower() == 'exercise' and not depth: q += 1
            if depth:
                depth += 1 if opens else -1 if closes else 0
                if depth: sol.append(take_marks(l)[0])
            elif opens and opens.group(1).lower() == 'answer':
                no = f'{c["num"]}-{q}' if c['num'] else str(q); depth = 1; sol.append(f'\n## {c["id"]}, ' + book['labels']['q'].format(no))
            else: out.append(take_marks(l)[0])
        with open(os.path.join(R, c['id'] + '.md'), 'w', encoding='utf-8') as f: f.write('\n'.join(out))
    with open(os.path.join(R, 'solutions.md'), 'w', encoding='utf-8') as f: f.write('\n'.join(sol) + '\n')
    pages, n = page_numbers(pdf); pages = unquote(pages)
    keep = range(1, min([n + 1] + [pages[x] for x in ('answers', 'glossary', 'lectures', 'sources') if x in pages]))     # the back matter starts with the solutions
    for p in keep: shutil.copyfile(os.path.join(D, 'pages', f'page-{p:03d}.jpg'), os.path.join(R, f'page-{p:03d}.jpg'))
    print(f'reader edition: {len(keep)} page images -> {R}')

safe = lambda s: re.sub(r'( - )+', ' - ', re.sub(r'\s+', ' ', re.sub(r'[/:*?"<>|\x00-\x1f\\]+', ' - ', unicodedata.normalize('NFC', s)))).strip()[:140].strip()

def dest(J, book):
    """Same rule as the videos (scripts/lib.mjs): next to a local source PDF; an explicit P2V_OUT or P2V_NEXT_TO_SOURCE=0 wins."""
    meta = read_json(os.path.join(J, 'paper', 'meta.json'), {}); title = safe(re.sub(r'[*=`$]', '', book['meta'].get('title', ''))) or os.path.basename(J)
    explicit = os.environ.get('P2V_OUT_EXPLICIT') == '1' or ('P2V_OUT_EXPLICIT' not in os.environ and os.environ.get('P2V_OUT'))
    if meta.get('source') == 'local' and os.path.exists(meta.get('file', '')) and not explicit and os.environ.get('P2V_NEXT_TO_SOURCE') != '0':
        return os.path.dirname(meta['file']), f'{safe(re.sub(r"[.]pdf$", "", os.path.basename(meta["file"]), flags=re.I))} - {title}'
    return (os.environ['P2V_OUT'] if explicit else BOOKS), f'{os.path.basename(J)} - {title}'

def build_parts(job, only=None):
    """[(book, pdf, html)], one per written chapter. With `only` the other chapters may be half written and nothing outside parts/ is touched,
    so several chapters can be built at the same time."""
    book = load(os.path.join(JOBS, job), only) if only else build(job)[0]
    ids = [c['id'] for c in book['chapters'] if c['written'] and (not only or c['id'] in only)]
    return [build(job, [i], part=True, draw=bool(only)) for i in ids]

def part_name(book):
    c = next(c for c in book['chapters'] if not c.get('hidden')); strip = lambda t: safe(re.sub(r'[*=`$]', '', t))
    return ' - '.join(x for x in (' '.join(y for y in (strip(book['meta'].get('title', '')), book['labels']['part'].format(c['num']) if c['num'] else '') if y), strip(c['title'])) if x)

def publish(job, book, pdf, html, with_html):
    J = os.path.join(JOBS, job); log = os.path.join(J, 'build', 'book', 'published.json'); ours = read_json(log, [])
    d, name = dest(J, book); name = part_name(book) if book['part'] else name; label = {'ko': '교재'}.get(book['lang'][:2], 'textbook'); done = []
    for src, ext in [(pdf, '.pdf')] + ([(html, '.html')] if with_html else []):
        for folder in dict.fromkeys([d, BOOKS]):
            p = os.path.join(folder, name + ext)
            if os.path.exists(p) and p not in ours: p = os.path.join(folder, f'{name} ({label}){ext}')     # never overwrite a file this job did not make
            if os.path.exists(p) and p not in ours: sys.exit(f'p2v book: {p} exists and was not made by this job; move it or change the title')
            try: os.makedirs(folder, exist_ok=True); shutil.copyfile(src, p); done.append(p); break
            except OSError as e: print(f'could not write to {folder}: {e.strerror}', file=sys.stderr)
        else: sys.exit('p2v book: could not write the finished book anywhere')
    with open(log, 'w', encoding='utf-8') as f: json.dump(sorted(set(ours) | set(done)), f, ensure_ascii=False, indent=1)
    print('\n'.join('published ' + p for p in done))

def main():
    a = sys.argv[1:]; job = a[0] if a and not a[0].startswith('--') else sys.exit(__doc__); J = os.path.join(JOBS, job)
    if '--init' in a: return init(J)
    only = [x.strip() for x in a[a.index('--chapters') + 1].split(',') if x.strip()] if '--chapters' in a else None
    if not os.path.exists(os.path.join(J, 'book', 'book.json')): sys.exit(f'p2v book: no textbook in this job yet (run: p2v book {job} --init)')
    split = '--split' in a
    try: made = build_parts(job, only) if split else [build(job, only)]
    except BookError as e: sys.exit(f'p2v book: {e}')
    book, pdf, html = made[0]
    if '--reader-edition' in a: reader_edition(J, book, pdf, only)
    if '--publish' in a:
        if only and not split: sys.exit('p2v book: publish the whole book, or single chapters with --split')
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'check_book.py'), job], capture_output=True, text=True)
        if 'FAIL 0  WARN 0' not in r.stdout: sys.exit(f'p2v book: not published, the check is not clean:\n{r.stdout[-1500:]}')
        try: ok = re.findall(r'^overall:\s*(\S+)', open(os.path.join(J, 'VERIFY_BOOK.md'), encoding='utf-8').read(), re.M)
        except FileNotFoundError: ok = []
        if not ok or ok[-1] != 'PASS': sys.exit(f'p2v book: not published, VERIFY_BOOK.md does not end with "overall: PASS" (run: p2v verify {job} --book)')
        from verify_scope import book_changes
        late = book_changes(J)
        if late is None:                                    # verified without a recorded snapshot: go by the file times
            srcs = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(J, 'book')) for f in fs if re.search(r'\.(md|py)$|terms\.json$', f) or os.path.basename(r) == 'claims']
            late = sorted(os.path.basename(p) for p in srcs if os.path.getmtime(p) > os.path.getmtime(os.path.join(J, 'VERIFY_BOOK.md')))
        if late: sys.exit(f'p2v book: not published, changed after the PASS: {", ".join(late)} (re-check: p2v verify {job} --book)')
        if not any(re.match(r'READER.*\.md$', f) for f in os.listdir(J)): print(f'note: no test reader has read this book (p2v verify {job} --book --reader)')
        for m in made: publish(job, *m, '--html' in a)

if __name__ == '__main__': main()
