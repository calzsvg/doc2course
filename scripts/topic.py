#!/usr/bin/env python3
"""A job that starts from a topic instead of a document: several sources are collected into one.

    ./p2v topic "<topic>" [--job ID]            create the job (prints its id); no source yet
    ./p2v source <job> <arXiv link or id | file.pdf | link> [--pages 12-30,41] [--title T] [--authors A] [--license L] [--why W] [--url U]
                                                add a source: an arXiv paper, a local PDF, a PDF link or a web page (printed to PDF)
                                                --url: where a local file was downloaded from (named in the book's list of sources)
    ./p2v source <job> --list                   the sources and their pages
    ./p2v source <job> --drop s2 [--force]      take a source out (renumbers the pages after it)

The chosen pages of all sources are joined into one paper/paper.pdf, so every later step (quotes with `page`, page images,
verification) works as with a single document. A page number is a page of that joined document; paper/meta.json "sources"
says which source and which original page it is. New sources go to the end: page numbers in use never change.
Add sources one after another, not in parallel.
"""
import hashlib, io, json, os, re, subprocess, sys, tempfile, urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2v_paths import ROOT, JOBS  # noqa: E402
from fetch_paper import JOB_RE, arxiv_doc, compact, finish, get, opt, skeleton, slug_id, source_kind  # noqa: E402

MAX_WHOLE = 60     # a longer source needs --pages: only what the book uses is read, quoted and verified
MAX_TOTAL = 700    # page images are rendered up to here (fetch_paper.render_pages)

def parse_pages(spec, n):
    """'3-5,9' -> [3, 4, 5, 9]; ValueError when it is not a page list of an n-page document."""
    out = []
    for part in str(spec).replace(' ', '').split(','):
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', part)
        if not m: raise ValueError(f'"{part}" is not a page or a range such as 3-7')
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= a <= b <= n: raise ValueError(f'{part}: the document has pages 1-{n}')
        out += [p for p in range(a, b + 1) if p not in out]
    return out

def source_of(meta, page):
    """(source, original page) behind a page of the joined document, or (None, None)."""
    for s in meta.get('sources') or []:
        a, b = s['pages']
        if a <= page <= b: return s, s['orig_pages'][page - a]
    return None, None

def origins(meta, pages):
    """The different documents behind these pages (two entries of one document count once)."""
    return {s['origin'] for s in (source_of(meta, p)[0] for p in pages) if s}

def read_meta(job):
    p = os.path.join(JOBS, job, 'paper', 'meta.json')
    if not JOB_RE.match(job) or not os.path.exists(p): sys.exit(f'no job "{job}" (create it: p2v topic "<topic>")')
    with open(p, encoding='utf-8') as f: m = json.load(f)
    if m.get('source') != 'topic': sys.exit(f'job "{job}" was made from one document; sources can only be added to a topic job')
    return m

def write_meta(P, meta):
    with open(os.path.join(P, 'meta.json'), 'w', encoding='utf-8') as f: json.dump(meta, f, ensure_ascii=False, indent=1)

def create(topic, job=None):
    job = job or slug_id(topic + '.pdf', topic.encode())
    if not JOB_RE.match(job): sys.exit(f'--job {job!r}: use letters, digits, . _ - only')
    J = os.path.join(JOBS, job); P = os.path.join(J, 'paper')
    if os.path.exists(J): sys.exit(f'job "{job}" exists already: {J}')
    os.makedirs(P); skeleton(J)
    write_meta(P, {'source': 'topic', 'doc_type': 'topic', 'id': job, 'job': job, 'title': topic, 'authors': [], 'date': '', 'sources': [], 'pages': 0,
                   'license': 'several sources: see "sources"', 'figure_reuse': 'NOT allowed: draw your own visuals (several sources with their own terms)'})
    open(os.path.join(P, 'paper.txt'), 'w').close()
    print(f'job: {job}\n{J}\nadd sources: p2v source {job} <link | file.pdf> --pages ... --why "..."')

def web_pdf(url):
    """A web page printed to PDF with headless Chromium: (pdf bytes, title)."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'page.pdf')
        r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'web_pdf.mjs'), url, out], capture_output=True, text=True)
        if r.returncode: sys.exit(f'could not read {url}: {r.stderr.strip()[-400:]}\nUse another source, or save the page as a PDF and add the file.')
        with open(out, 'rb') as f: return f.read(), json.loads(r.stdout)['title']

def load_source(src):
    """(info, pdf bytes) of any supported source."""
    kind = source_kind(src)
    if kind == 'arxiv':
        m, pdf = arxiv_doc(src)
        return {'kind': 'arxiv', 'origin': f'https://arxiv.org/abs/{m["id"]}', 'url': m['abs_url'], 'title': m['title'], 'authors': m['authors'], 'date': m['date'], 'license': m['license']}, pdf
    if kind == 'local':
        path = os.path.abspath(os.path.expanduser(src))
        with open(path, 'rb') as f: pdf = f.read()
        return {'kind': 'local', 'origin': 'sha256:' + hashlib.sha256(pdf).hexdigest(), 'file': path, 'title': os.path.splitext(os.path.basename(path))[0]}, pdf
    if kind != 'url': sys.exit(f'not an arXiv id or link, an existing PDF file, or a link: {src}')
    url = urllib.parse.urldefrag(src)[0]; data = get(url)
    info = {'kind': 'url', 'origin': url, 'url': url, 'title': ''}
    if data.startswith(b'%PDF'): info['title'] = os.path.splitext(os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(url).path)))[0]
    else: data, info['title'] = web_pdf(url); info['kind'] = 'web'
    return info, data

def pdf_reader(data):
    from pypdf import PdfReader
    try: r = PdfReader(io.BytesIO(data)); len(r.pages); return r
    except Exception as e: sys.exit(f'not a readable PDF: {e}')

def rebuild(job, meta):
    """Join the chosen pages of every source and write the text, the page images and meta.json again."""
    from pypdf import PdfWriter
    J = os.path.join(JOBS, job); P = os.path.join(J, 'paper'); at, w = 0, PdfWriter()
    if not meta['sources']:
        for f in ('paper.pdf', 'paper.txt'):
            if os.path.exists(os.path.join(P, f)): os.remove(os.path.join(P, f))
        open(os.path.join(P, 'paper.txt'), 'w').close(); meta['pages'] = 0; write_meta(P, meta); return
    for s in meta['sources']:
        with open(os.path.join(P, 'sources', s['id'] + '.pdf'), 'rb') as f: r = pdf_reader(f.read())
        for p in s['orig_pages']:
            pg = r.pages[p - 1]; pg.pop('/Annots', None); w.add_page(pg)      # links lead to pages that are not here, and some cannot be copied
        s['pages'] = [at + 1, at + len(s['orig_pages'])]; at += len(s['orig_pages'])
    buf = io.BytesIO(); w.write(buf); finish(J, P, buf.getvalue(), meta)

def add(job, src, pages=None, url=None, authors=None, **given):
    meta = read_meta(job); info, pdf = load_source(src)
    if url and info['kind'] == 'local': info.update(kind='url', url=url)
    if authors: info['authors'] = [x.strip() for x in authors.split(',')]
    n = len(pdf_reader(pdf).pages)
    if not pages and n > MAX_WHOLE: sys.exit(f'{info["title"] or src} has {n} pages: name the ones the book needs, e.g. --pages 12-30 (its table of contents helps)')
    try: chosen = parse_pages(pages, n) if pages else list(range(1, n + 1))
    except ValueError as e: sys.exit(f'--pages {e}')
    had = {p for s in meta['sources'] if s['origin'] == info['origin'] for p in s['orig_pages']}
    new = [p for p in chosen if p not in had]      # the same document again: only pages it did not have
    if not new: sys.exit(f'these pages of {info["origin"]} are in the job already')
    total = sum(len(s['orig_pages']) for s in meta['sources']) + len(new)
    if total > MAX_TOTAL: sys.exit(f'that makes {total} source pages; {MAX_TOTAL} is the limit. Choose fewer pages, or split the topic into several jobs')
    info.update({k: v for k, v in given.items() if v})
    sid = 's%d' % (max([int(s['id'][1:]) for s in meta['sources']], default=0) + 1)
    d = os.path.join(JOBS, job, 'paper', 'sources'); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, sid + '.pdf'), 'wb') as f: f.write(pdf)
    meta['sources'].append({'id': sid, **info, 'license': info.get('license') or 'unknown', 'accessed': date.today().isoformat(), 'orig_pages': new})
    rebuild(job, meta); show(meta)

def drop(job, sid, force=False):
    meta = read_meta(job); k = next((i for i, s in enumerate(meta['sources']) if s['id'] == sid), None)
    if k is None: sys.exit(f'no source {sid}')
    if (os.path.exists(os.path.join(JOBS, job, 'book', 'book.json')) or os.path.exists(os.path.join(JOBS, job, 'script.json')) and used(job)) and not force:
        sys.exit(f'the job already cites source pages, and dropping {sid} renumbers them. Fix every "page"/"pages" afterwards, then repeat with --force')
    meta['sources'].pop(k); os.remove(os.path.join(JOBS, job, 'paper', 'sources', sid + '.pdf')); rebuild(job, meta); show(meta)

def used(job):
    p = os.path.join(JOBS, job, 'claims.json')
    if not os.path.exists(p): return False
    with open(p, encoding='utf-8') as f: return any(c.get('page') or c.get('pages') for c in json.load(f).get('claims', []))

def show(meta):
    print(f'\n{meta["job"]}: {meta["title"]}' + ('' if meta['sources'] else '\n  no sources yet'))
    for s in meta['sources']:
        a, b = s['pages']; print(f'  {s["id"]}  pages {a}-{b} = p. {compact(s["orig_pages"])} of {s["title"] or s["origin"]}  [{s["kind"]}, license: {s["license"]}]')

def main():
    a = sys.argv[1:]
    if len(a) < 2: sys.exit(__doc__)
    cmd = a.pop(0)
    if cmd == 'topic':
        job = opt(a, '--job'); topic = ' '.join(a).strip()
        if not topic: sys.exit('usage: p2v topic "<topic>" [--job ID]')
        return create(topic, job)
    job = a.pop(0); sid = opt(a, '--drop'); kw = {k: opt(a, '--' + k) for k in ('pages', 'title', 'license', 'why', 'url', 'authors')}
    if '--list' in a: return show(read_meta(job))
    if sid: return drop(job, sid, '--force' in a)
    if len(a) != 1: sys.exit('usage: p2v source <job> <arXiv link | file.pdf | link> [--pages 12-30] [--title T] [--license L] [--why W]')
    add(job, a[0], **kw)

if __name__ == '__main__': main()
