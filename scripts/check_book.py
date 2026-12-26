#!/usr/bin/env python3
"""Mechanical check of a textbook (`p2v check <job> --book`; layer 1 of references/verification.md, "Textbook").

    python3 scripts/check_book.py <job> [--chapters ch01,ch02]

  * reader     book.json holds the reader profile (asked before writing, see references/textbook.md) and the level
  * sources    every claim in book/claims/*.json against the source text; `checks` arithmetic is recomputed
  * markers    {c:..} {p:..} {def:..} and [[..]] point to something that exists; used claims only
  * coverage   every point of book/inventory.json is taught by a block marked {p:<id>} or has a written `skip` reason;
               topic jobs: every point names source pages, of two independent sources unless `one_source` says why not
  * numbers    a number in the text comes from a claim cited in the same section (small counts 0-10 are free)
  * terms      every new term is defined, and never used before its definition
  * structure  worked examples, summaries, exercises with solutions, analogies for beginners, captions, figures referred to
  * lecture    linked scenes and sections match in both directions (book.json "lectures")
  * layout     build/book/layout.json of the last `p2v book`: overflow, text cut off in figures, nearly empty pages
Writes build/VERIFY_BOOK_auto.md. Exit code 1 if anything FAILs. Required before verification: FAIL 0, WARN 0.
"""
import html, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bookmd import MATH, BookError, LEVELS, lecture_links, load, plain, read_json, sections, walk  # noqa: E402
from check_claims import check_sources, claim_numbers, nums  # noqa: E402
from p2v_paths import JOBS  # noqa: E402
from topic import origins, source_of  # noqa: E402

SOURCES = ('asked', 'override', 'unattended')
# Words that point the reader to material they never saw (lecture slides, handouts); papers may be named.
# "원본" alone is fine (the original image, the original data); "원본 강의", "원본은", "원본을 따라" speak about the source.
DECK = re.compile(r'슬라이드|강의\s?자료|해설자|원본\s?(?:강의|그림|그래프|문서|교재|자료|저자)|원본(?:은|에서는|에는|의 (?:답|정확한|표기|설명))(?=\s)|원본을 따라'
                  r'|\b(?:this|the|on|see|next|previous) slides?\b|\bslide \d|\bthe (?:original|source) (?:lecture|deck|notes|handout|figure|plot|graph)s?\b|\bthe source (?:says|writes|calls|shows|states|uses)\b', re.I)
RAW = re.compile(r'(?<![A-Za-z0-9_\\])[A-Za-zα-ωΑ-Ωϵ][\u0300-\u036f]*_[A-Za-z0-9α-ωϵ{*]|[A-Za-z][\u0300-\u036f]')   # V_M, x̂ outside $...$

def outside_math(b):
    """The text of a block that prints as it is typed: without formulas and `code`."""
    s = {'p': lambda: b['text'], 'h': lambda: b['text'], 'fig': lambda: b['caption'], 'box': lambda: b['title'],
         'table': lambda: ' | '.join(c for r in [b['head'], *b['rows']] for c in r) + ' ' + b['caption']}.get(b['t'], lambda: '')()
    return re.sub(r'`[^`]*`', ' ', MATH.sub(' ', s or ''))

def svg_text(book, b):
    p = os.path.join(book['dir'], b['src'])
    if not (p.endswith('.svg') and os.path.exists(p)): return ''
    with open(p, encoding='utf-8') as f: return '\n'.join(html.unescape(re.sub(r'<[^>]+>', '', x)) for x in re.findall(r'<text[^>]*>(.*?)</text>', f.read(), re.S))

def reader_problem(meta):
    """Why the textbook may not be written yet ('' when the reader's background is known)."""
    r = meta.get('reader_profile') or {}
    if r.get('source') not in SOURCES:
        return ('book.json has no reader_profile: ask the user first (level samples + what they already know, references/textbook.md "Ask first"), '
                'then record {"source": "asked", "level": ..., "knows": [...], "new": [...]}')
    if (r.get('level') or meta.get('level')) not in LEVELS: return f'reader_profile.level must be one of {", ".join(LEVELS)}'
    if not isinstance(r.get('knows'), list) or not isinstance(r.get('new'), list): return 'reader_profile needs "knows" and "new": lists of prerequisite concepts (may be empty)'
    return ''

def term_re(t):
    """Matches a term as written in running text: Latin words on word boundaries, Hangul as a substring (particles follow it);
    a term of one or two syllables only at the start of a word ("우도" is not in "경우도")."""
    forms = [x for x in [t.get('term', ''), *t.get('aliases', [])] if x]
    one = lambda x: (r'(?<![A-Za-z0-9])' if re.match(r'[A-Za-z0-9]', x) else '(?<![가-힣])' if re.fullmatch('[가-힣]{1,2}', x) else '') + re.escape(x) + (r'(?:s|es)?(?![A-Za-z0-9])' if re.search(r'[A-Za-z0-9]$', x) else '')
    return re.compile('|'.join(one(x) for x in sorted(forms, key=len, reverse=True)), re.I) if forms else None

def check(J, only=None):
    rows = []; add = lambda st, i, d: rows.append((st, str(i), d))
    book = load(J); meta = book['meta']; claims = book['claims']['claims']; by = {c.get('id'): c for c in claims}
    chosen = [c for c in book['chapters'] if not only or c['id'] in only]
    pr = reader_problem(meta)
    if pr: add('FAIL', 'reader', pr)
    prof = meta.get('reader_profile') or {}; level = prof.get('level') or meta.get('level')
    for f in ('title', 'one_line', 'reader'):
        if not meta.get(f): add('WARN', 'book.json', f'"{f}" is empty')
    if not meta.get('level_sample'): add('WARN', 'book.json', '"level_sample" is empty: keep the sample text the reader chose; every chapter writer matches it')
    for c in chosen:
        if not c['written']: add('FAIL', c['id'], f'book/{c["id"]}.md is not written yet')
    # sources
    src = read_json(os.path.join(J, 'paper', 'meta.json'), {}); topic = src.get('source') == 'topic'
    # a document is covered page by page; a topic by its syllabus (inventory.json "topics"), each point backed by source pages
    inv = book['inventory'].get('topics' if topic else 'pages', []); points = {}
    if not only or any(c.get('id') for c in claims): rows += check_sources(J, claims, None)
    failed = {r[1] for r in rows if r[0] == 'FAIL'}
    # inventory
    for pg in inv:
        if topic and not pg.get('points'): add('WARN', f'topic {pg.get("id")}', 'syllabus topic without points in inventory.json')
        if pg.get('kind') == 'content' and not pg.get('points') and not pg.get('skip'): add('WARN', f'p.{pg.get("page")}', 'content page without points in inventory.json')
        for q in pg.get('points', []):
            if q.get('id') in points: add('FAIL', q.get('id'), 'duplicate point id in inventory.json')
            points[q.get('id')] = {**q, 'page': pg.get('page')}
            if not topic or q.get('skip'): continue
            pgs = q.get('pages') or []; points[q.get('id')]['page'] = ', '.join(map(str, pgs)); bad = [p for p in pgs if type(p) is not int or source_of(src, p)[0] is None]
            if bad: add('FAIL', q.get('id'), f'no such source page: {bad}')
            elif not pgs: add('FAIL', q.get('id'), 'no source: give "pages" (the source pages that teach this point), or find a source, or "skip" it')
            elif len(origins(src, pgs)) < 2 and not q.get('one_source'): add('WARN', q.get('id'), 'only one source says this: add a page of an independent source, or "one_source": "why one is enough"')
    npages = src.get('pages') or 0
    listed = {pg.get('page') for pg in inv}; rng = meta.get('pages') or [1, npages]
    miss = [p for p in range(int(rng[0]), int(rng[1]) + 1) if p not in listed]
    if miss and not topic: add('WARN', 'inventory', f'source pages not listed: {miss[:12]}{" ..." if len(miss) > 12 else ""}')
    if not inv: add('FAIL', 'inventory', 'inventory.json lists no ' + ('topics (the syllabus)' if topic else 'pages'))
    if topic and not only:
        cited = {p for q in points.values() for p in q.get('pages') or []} | {p for c in claims for p in [*(c.get('pages') or []), c.get('page')] if p}
        for s in src.get('sources', []):
            if not any(s['pages'][0] <= p <= s['pages'][1] for p in cited if type(p) is int): add('WARN', s['id'], f'source "{s["title"]}" is never cited: use it or leave it out (p2v source <job> --drop {s["id"]})')
    # walk the text
    secs = sections(book); used_c, taught, defs, order, exempt = set(), {}, {}, [], ('lead',)
    terms = {t.get('id'): t for t in book['terms']}
    for t in book['terms']:
        if not t.get('id') or not t.get('term'): add('FAIL', 'terms.json', f'a term needs id and term: {t}')
    for sid, ch, items in secs:
        for b, box in items:
            for c in b['marks']['c']:
                used_c.add(c)
                if c not in by: add('FAIL', f'{ch["id"]}:{b["line"]}', f'{{c:{c}}}: no such claim')
            for p in b['marks']['p']:
                if p not in points: add('FAIL', f'{ch["id"]}:{b["line"]}', f'{{p:{p}}}: no such point in inventory.json')
                taught.setdefault(p, []).append(f'{ch["id"]}:{b["line"]}')
            for d in b['marks']['def']:
                if d not in terms: add('FAIL', f'{ch["id"]}:{b["line"]}', f'{{def:{d}}}: no such term in terms.json')
                elif d in defs: add('WARN', f'{ch["id"]}:{b["line"]}', f'term "{terms[d]["term"]}" is defined twice (first at {defs[d][0]})')
                defs.setdefault(d, (f'{ch["id"]}:{b["line"]}', len(order)))
            order.append((sid, ch, b, box))
    in_scope = lambda ch: not only or ch['id'] in only
    whole = not only and all(c['written'] for c in book['chapters'])
    # coverage of the source
    ch_pts = {p for c in chosen for p in c['spec'].get('points', [])} if only else None
    for i, q in points.items():
        if q.get('skip'): continue
        if i not in taught and (whole or (ch_pts and i in ch_pts)): add('FAIL', i, f'missing-coverage (source p. {q["page"]}): {q.get("text", "")[:90]}')
        if i in taught and all(w[2]['t'] in ('fig', 'code', 'h') for w in order if i in w[2]['marks']['p']): add('WARN', i, 'marked only on a figure, code block or heading: explain the point in the text')
    # numbers
    allowed = set()
    for k in book['claims'].get('allow_numbers', {}): allowed.update(nums(k) or [k])
    vouch = {i: claim_numbers(c) for i, c in by.items() if i not in failed}
    anywhere = set().union(*vouch.values()) if vouch else set()
    for sid, ch, items in secs:
        if not in_scope(ch): continue
        here = set().union(*[vouch.get(c, set()) for b, _ in items for c in b['marks']['c']]) if items else set()
        for b, box in items:
            if b['t'] == 'code' and b['lang'] not in ('', 'text', 'output'): continue
            text = plain(b, own=True)
            if b['t'] == 'fig': text += '\n' + svg_text(book, b)
            for x in dict.fromkeys(nums(text)):
                if x in allowed or x in here or re.fullmatch(r'\d|10', x): continue
                pw = re.fullmatch(r'(-?[\d.]+)\^\d', x)      # 0.6^2: a square of a covered number
                if pw and (pw.group(1) in here or re.fullmatch(r'-?(\d|10)', pw.group(1))): continue
                if x.startswith('-') and re.fullmatch(r'-(\d|10)', x) and x[1:] in here: continue
                add('WARN', f'{ch["id"]}:{b["line"]}', f'number {x} ' + ('comes from a claim that this section does not cite: add {c:...}' if x in anywhere else 'is not covered by any claim') + f': "{" ".join(text.split())[:60]}"')
    for c in claims:
        if c.get('id') not in used_c and whole and not any(c.get('id') in d.get('from', []) for d in claims): add('WARN', c.get('id'), 'claim is never cited in the text')
    # terms: defined once, before their first use
    knows = ' '.join(prof.get('knows', [])).lower()
    for i, t in terms.items():
        if not t.get('term'): continue
        if t.get('known'):
            if not t.get('reason') and t['term'].lower() not in knows and not any(a.lower() in knows for a in t.get('aliases', [])):
                add('WARN', i, f'"{t["term"]}" is marked known, but the reader did not say so (reader_profile.knows): define it or give a "reason"')
            continue
        if not t.get('def'): add('WARN', i, f'"{t["term"]}" has no "def" for the glossary')
        if i not in defs:
            if whole: add('FAIL', i, f'"{t["term"]}" is a new term, but no block defines it ({{def:{i}}})')
            continue
        rx, at = term_re(t), defs[i][1]; home = order[at][:2]; mine = [x.lower() for x in [t['term'], *t.get('aliases', [])] if x]
        # a longer term that contains this one ("주성분 분석" around "주성분") is a term of its own, not a use of this one
        longer = [x for k, o in terms.items() if k != i for x in [o.get('term', ''), *o.get('aliases', [])] if any(m in x.lower() and m != x.lower() for m in mine)]
        cover = re.compile('|'.join(map(re.escape, sorted(longer, key=len, reverse=True))), re.I) if longer else None
        for sid, ch, b, box in order[:at]:
            if b['t'] in ('h', 'code') or any(x in exempt for x in box) or b['t'] in ('box', 'quote', 'list'): continue
            # "constrained optimization: [[ch02]]" in an overview is a signpost, not a use
            if any(x in (home[0], home[1]['id']) or x in {s['anchor'] for s in home[1]['sections']} for x in re.findall(r'\[\[([^\]|]+)', str(b.get('text', '')))): continue
            text = plain(b, own=True); m = rx.search(cover.sub(' ', text) if cover else text)
            if m and in_scope(ch): add('WARN', f'{ch["id"]}:{b["line"]}', f'uses "{m.group(0)}" before it is defined at {defs[i][0]}'); break
    # structure
    paper = read_json(os.path.join(J, 'paper', 'meta.json'), {}).get('doc_type') == 'paper'
    allow_words = [w.lower() for w in meta.get('allow_words', {})]; refs = set()
    for c in book['chapters']:
        if c['written']: refs |= set(re.findall(r'\[\[(?:sec:(?=\w+:))?([^\]]+)\]\]', open(os.path.join(book['dir'], c['id'] + '.md'), encoding='utf-8').read()))
    for c in chosen:
        if not c['written']: continue
        kinds = [b['kind'] for b, _ in walk(c['blocks']) if b['t'] == 'box']; spec = c['spec']
        if c['num']:
            if not c['lead']: add('WARN', c['id'], 'no opening line: put "> the chapter in one sentence" under the title')
            if 'summary' not in kinds: add('WARN', c['id'], 'no :::summary box')
            if 'example' not in kinds and not spec.get('no_example'): add('WARN', c['id'], 'no worked :::example (or give "no_example": "reason" in book.json)')
            if 'exercise' not in kinds and meta.get('exercises', True): add('WARN', c['id'], 'no :::exercise (book.json "exercises": false turns them off)')
            if level == 'beginner' and 'analogy' not in kinds and not spec.get('no_analogy'): add('WARN', c['id'], 'beginner level: no :::analogy (or "no_analogy": "reason")')
            for s in c['sections']:
                if s['anchor'].startswith(c['id'] + '-sec'): add('WARN', f'{c["id"]}:{s["line"]}', f'section "{s["title"]}" has no id: write "## title {{#sec:name}}" (lecture links need it)')
        for b, box in walk(c['blocks']):
            w = f'{c["id"]}:{b["line"]}'
            if b['t'] == 'box' and b['kind'] == 'exercise' and not any(x['t'] == 'box' and x['kind'] == 'answer' for x in b['blocks']): add('FAIL', w, 'exercise without an :::answer')
            if b['t'] == 'box' and b['kind'] == 'answer' and 'exercise' not in box: add('FAIL', w, ':::answer outside an :::exercise')
            if b['t'] == 'box' and not b['blocks']: add('FAIL', w, f'empty :::{b["kind"]} box')
            if b['t'] == 'fig' and not b['caption']: add('WARN', w, 'figure without a caption')
            if b['t'] == 'fig' and (not b['id'] or b['id'] not in refs): add('WARN', w, f'figure is never mentioned in the text: give it an id and write [[{b["id"] or "fig:name"}]] where it is discussed')
            if b['t'] in ('p', 'table', 'fig', 'box', 'h') and not paper and not meta.get('source_refs'):
                m = DECK.search(plain(b, own=True) + ('\n' + svg_text(book, b) if b['t'] == 'fig' else ''))
                if m and m.group(0).lower() not in allow_words: add('WARN', w, f'"{m.group(0)}" points to material the reader never sees (allow with book.json "allow_words": {{"word": "reason"}})')
            m = RAW.search(outside_math(b))
            if m: add('WARN', w, f'"{m.group(0)}" prints as typed: write it as a formula, $...$')
    for i, t in terms.items():
        m = RAW.search(re.sub(r'`[^`]*`', ' ', MATH.sub(' ', t.get('def') or '')))
        if m: add('WARN', i, f'glossary: "{m.group(0)}" prints as typed: write it as a formula, $...$')
    for d in book['duplicate_ids']: add('FAIL', d, 'id is used twice')
    # lecture links, both directions
    if meta.get('lectures'):
        links = lecture_links(book, JOBS); rows += links['problems']; no = meta.get('no_lecture', {})
        for c in book['chapters']:
            here = [s['anchor'] for s in c['sections']]
            if c['num'] and links['lectures'] and not {c['id'], *here} & (set(links['by_section']) | set(no)):      # the lectures of a course come one after another
                add('INFO', c['id'], 'no lecture teaches this chapter yet'); continue
            for s in c['sections'] if c['num'] else []:
                if s['anchor'] not in links['by_section'] and s['anchor'] not in no and c['id'] not in links['by_section'] and links['lectures']:
                    add('WARN', s['anchor'], f'no lecture scene teaches section {s["num"]} "{s["title"]}" (or list it in book.json "no_lecture" with a reason)')
        for i in no:
            if i not in {s['anchor'] for c in book['chapters'] for s in c['sections']}: add('WARN', i, 'no_lecture names an unknown section')
    # last build
    bd, lf = os.path.join(J, 'build', 'book'), 'layout_draft.json' if only else 'layout.json'; lay = read_json(os.path.join(bd, lf), {})
    if only and len(only) == 1:                            # the chapter built as its own PDF (p2v book --split), if that is newer
        pf = os.path.join('parts', only[0], 'layout.json'); age = lambda f: os.path.getmtime(os.path.join(bd, f)) if os.path.exists(os.path.join(bd, f)) else 0
        if age(pf) and (age(pf) > age(lf) or lay.get('chapters') != only): lf, lay = pf, read_json(os.path.join(bd, pf), {})
    if only and lay.get('chapters') != only: lay = {}      # the last draft was another chapter
    if not lay: add('INFO', 'layout', 'not built yet: run `p2v book`' + (f' --chapters {",".join(only)}' if only else ''))
    else:
        src = [os.path.join(r, f) for r, _, fs in os.walk(book['dir']) for f in fs if not f.startswith('.') and '__pycache__' not in r]
        srcs = [p for p in src if not re.search(r'inventory\.json$|[\\/]claims[\\/]', p) and (not only or re.sub(r'^figures_', '', os.path.basename(p)[:-3]) in only)]
        if srcs and os.path.getmtime(os.path.join(bd, lf)) < max(map(os.path.getmtime, srcs)): add('WARN', 'layout', 'the book changed after the last build: run `p2v book` again')
        for r in lay.get('problems', []): add(r[0], r[1], r[2])
        times = [os.path.join(JOBS, l.get('job', ''), 'build', 'timing.json') for l in meta.get('lectures', [])]
        times = [p for p in times if os.path.exists(p)]
        if times and os.path.getmtime(os.path.join(bd, lf)) < max(map(os.path.getmtime, times)): add('WARN', 'lecture', 'the lecture timing changed after the last build: run `p2v book` again so the lecture times are right')
    stats = {'chapters': len(chosen), 'claims': len(claims), 'points': len(points), 'skipped': sum(bool(q.get('skip')) for q in points.values()), 'taught': len(taught), 'terms': len(terms),
             'checks': sum(len(c.get('checks', [])) for c in claims)}
    return rows, stats

def main():
    args = [a for a in sys.argv[1:] if a != '--book']
    if not args: sys.exit(__doc__)
    only = None
    if '--chapters' in args: i = args.index('--chapters'); only = [x.strip() for x in args[i + 1].split(',') if x.strip()]; del args[i:i + 2]
    J = os.path.join(JOBS, args[0])
    try: rows, st = check(J, only)
    except BookError as e: rows, st = [('FAIL', 'book', str(e))], {}
    seen = set(); rows = [r for r in rows if not (r in seen or seen.add(r))]
    nf, nw = sum(r[0] == 'FAIL' for r in rows), sum(r[0] == 'WARN' for r in rows)
    os.makedirs(os.path.join(J, 'build'), exist_ok=True); out = os.path.join(J, 'build', 'VERIFY_BOOK_auto.md')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'# Mechanical check of the textbook: {args[0]}\n\nFAIL {nf} · WARN {nw} · ' + ' · '.join(f'{k} {v}' for k, v in st.items()) + '\n\n| status | id | detail |\n|---|---|---|\n')
        for r in rows: f.write(f'| {r[0]} | {r[1]} | {r[2].replace("|", "/")} |\n')
    for r in sorted(rows, key=lambda r: ('FAIL', 'WARN', 'REVIEW', 'INFO', 'PASS').index(r[0])):
        if r[0] not in ('PASS', 'REVIEW'): print(f'{r[0]:5} {r[1]:14} {r[2]}')
    print(f'\nFAIL {nf}  WARN {nw}  PASS {sum(r[0] == "PASS" for r in rows)}  REVIEW {sum(r[0] == "REVIEW" for r in rows)}  '
          + ' '.join(f'{k}={v}' for k, v in st.items()) + f'  -> {out}')
    sys.exit(1 if nf else 0)

if __name__ == '__main__': main()
