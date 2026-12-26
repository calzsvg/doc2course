"""The textbook's Markdown dialect: parser, numbering, HTML (standard library only; described in references/textbook.md).

A book lives in <jobs>/<job>/book/: book.json, inventory.json, terms.json, <chapter>.md, claims/<chapter>.json, figures/.
Besides plain Markdown (headings, lists, tables, code, $math$, $$math$$, **bold**, *italic*, ==highlight==, links):
  :::kind title {#ex:id} ... :::   boxes: analogy key warn start example note summary exercise (with a nested answer)
  ![caption](figures/x.svg){#fig:x}   figure;   "Table: caption {#tab:x}" under a table;   $$...$$ {#eq:x}
  [[fig:x]] [[sec:x]] [[ex:x]] ...    numbered cross references
  {c:id,id}   claims that back this block      {p:3.1}   source point taught here      {def:term}   term defined here
The last three are invisible in the book; scripts/check_book.py checks them.
"""
import html, json, os, re
from fetch_paper import compact

BOXES = ('analogy', 'key', 'warn', 'start', 'example', 'note', 'summary', 'exercise', 'answer')
LABELS = {
    'ko': {'analogy': '일상 비유', 'key': '핵심', 'warn': '헷갈리기 쉬운 부분', 'start': '시작 전에', 'example': '예제', 'note': '더 알아보기',
           'summary': '핵심 정리', 'exercise': '스스로 확인하기', 'answer': '풀이', 'fig': '그림 {}', 'tab': '표 {}', 'eq': '식 ({})', 'ex': '예제 {}',
           'q': '문제 {}', 'sec': '{}절', 'ch': '{}장', 'part': '{}강', 'toc': '차례', 'glossary': '용어 정리', 'answers': '문제 풀이', 'lecture': '강의',
           'lectures': '강의와 함께 보기', 'section': '교재', 'time': '강의 시각', 'level': '대상 독자', 'src': '원문 {}쪽', 'page': '쪽', 'term': '용어', 'meaning': '뜻',
           'nolecture': '교재에서만 다룸', 'sources': '참고 자료', 'pp': 'PDF {}쪽', 'read': '{} 확인'},
    'en': {'analogy': 'Everyday analogy', 'key': 'Key point', 'warn': 'Easy to confuse', 'start': 'Before you start', 'example': 'Example', 'note': 'Going further',
           'summary': 'Summary', 'exercise': 'Check yourself', 'answer': 'Solution', 'fig': 'Figure {}', 'tab': 'Table {}', 'eq': 'Equation ({})', 'ex': 'Example {}',
           'q': 'Exercise {}', 'sec': 'Section {}', 'ch': 'Chapter {}', 'part': 'Lecture {}', 'toc': 'Contents', 'glossary': 'Glossary', 'answers': 'Solutions', 'lecture': 'Lecture',
           'lectures': 'Reading along with the lecture', 'section': 'Book', 'time': 'Lecture time', 'level': 'For', 'src': 'source p. {}', 'page': 'page', 'term': 'Term', 'meaning': 'Meaning',
           'nolecture': 'book only', 'sources': 'Sources', 'pp': 'PDF p. {}', 'read': 'read {}'}}
LEVELS = ('beginner', 'standard', 'advanced', 'custom')

MARK = re.compile(r'[ \t]?\{(c|p|def):\s*([^{}]+?)\s*\}')
ATTR = re.compile(r'\{#([\w:.\-가-힣]+)\}')
WIDTH = re.compile(r'\{w:(\d{1,3})%\}')
MATH = re.compile(r'(?<!\\)\$(?!\s)((?:\\.|[^$\\])+?)(?<!\s)\$(?!\d)')
CODE = re.compile(r'(`+)(.+?)\1')
ITEM = re.compile(r'^(\s*)([-*+]|\d+[.)])\s+(.*)$')
FENCE = re.compile(r'^(\s*)```\s*([\w+-]*)\s*$')
esc = lambda s: html.escape(str(s), quote=True)

def take_marks(s):
    """(text without markers, {'c': [...], 'p': [...], 'def': [...]}); text inside `code` and $math$ is left alone."""
    held, marks = [], {'c': [], 'p': [], 'def': []}
    def hold(m): held.append(m.group(0)); return f'\x01{len(held) - 1}\x01'
    s = CODE.sub(hold, s); s = MATH.sub(hold, s)
    def grab(m): marks[m.group(1)] += [x.strip() for x in m.group(2).split(',') if x.strip()]; return ''
    s = MARK.sub(grab, s)
    while '\x01' in s: s = re.sub(r'\x01(\d+)\x01', lambda m: held[int(m.group(1))], s)
    return s, marks

def _merge(a, b):
    for k in a: a[k] += b[k]

class BookError(Exception): pass

def _block(t, line, **kw): return {'t': t, 'line': line, 'marks': {'c': [], 'p': [], 'def': []}, **kw}

def _split_row(l):
    """Cells of a table line; '|' inside $math$, `code` or after a backslash does not split."""
    l = l.strip(); l = l[1:] if l.startswith('|') else l; l = l[:-1] if l.endswith('|') and not l.endswith('\\|') else l
    held = []
    def hold(m): held.append(m.group(0)); return f'\x01{len(held) - 1}\x01'
    l = CODE.sub(hold, l); l = MATH.sub(hold, l); l = l.replace('\\|', '\x02')
    back = lambda c: re.sub(r'\x01(\d+)\x01', lambda m: held[int(m.group(1))], c).replace('\x02', '|').strip()
    return [back(c) for c in l.split('|')]

SEP = re.compile(r'^(?=.*(?:\||--))\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$')

def _starts_block(lines, i):
    l = lines[i]
    return bool(re.match(r'^\s*(:::|```|\$\$|#{1,4}\s|>|!\[.*\]\()', l) or ITEM.match(l) or re.match(r'^\s*(-{3,}|\*{3,})\s*$', l)
                or (l.lstrip().startswith('|') and i + 1 < len(lines) and SEP.match(lines[i + 1])))

def parse(text, line0=1):
    """Markdown text -> list of blocks. Every block keeps its first source line and its markers."""
    lines, out, i = text.replace('\r\n', '\n').replace('\t', '    ').split('\n'), [], 0
    n = len(lines)
    while i < n:
        l, ln = lines[i], line0 + i
        s = l.strip()
        if not s: i += 1; continue
        m = re.match(r'^\s*:::\s*([A-Za-z]+)\s*(.*)$', l)
        if m:
            kind, title = m.group(1).lower(), m.group(2)
            if kind not in BOXES: raise BookError(f'line {ln}: unknown box ":::{kind}" (known: {", ".join(BOXES)})')
            depth, j, fence = 1, i + 1, False
            while j < n:
                if FENCE.match(lines[j]) or (fence and lines[j].strip() == '```'): fence = not fence
                elif not fence:
                    if re.match(r'^\s*:::\s*[A-Za-z]', lines[j]): depth += 1
                    elif re.match(r'^\s*:::\s*$', lines[j]): depth -= 1
                if depth == 0: break
                j += 1
            if depth: raise BookError(f'line {ln}: ":::{kind}" is never closed')
            title, marks = take_marks(title); a = ATTR.search(title); title = ATTR.sub('', title).strip()
            b = _block('box', ln, kind=kind, title=title, id=a.group(1) if a else '', blocks=parse('\n'.join(lines[i + 1:j]), ln + 1)); _merge(b['marks'], marks)
            out.append(b); i = j + 1; continue
        if re.match(r'^\s*:::\s*$', l): raise BookError(f'line {ln}: ":::" closes nothing')
        m = FENCE.match(l)
        if m:
            j = i + 1
            while j < n and lines[j].strip() != '```': j += 1
            if j >= n: raise BookError(f'line {ln}: code block is never closed')
            ind = len(m.group(1))
            out.append(_block('code', ln, lang=m.group(2), text='\n'.join(x[ind:] if x[:ind].isspace() or not ind else x for x in lines[i + 1:j]))); i = j + 1; continue
        if s.startswith('$$'):
            buf, j = s[2:], i
            while '$$' not in buf:
                j += 1
                if j >= n: raise BookError(f'line {ln}: "$$" is never closed')
                buf += '\n' + lines[j]
            tex, rest = buf.split('$$', 1); rest, marks = take_marks(rest); a = ATTR.search(rest)
            if ATTR.sub('', rest).strip(): raise BookError(f'line {ln}: text after a display formula: put it on its own line')
            b = _block('math', ln, tex=tex.strip(), id=a.group(1) if a else ''); _merge(b['marks'], marks); out.append(b); i = j + 1; continue
        m = re.match(r'^(#{1,4})\s+(.*)$', s)
        if m:
            t, marks = take_marks(m.group(2)); a = ATTR.search(t)
            b = _block('h', ln, level=len(m.group(1)), text=ATTR.sub('', t).strip(), id=a.group(1) if a else ''); _merge(b['marks'], marks); out.append(b); i += 1; continue
        m = re.match(r'^!\[(.*)\]\(([^)\s]+)\)\s*(.*)$', s)
        if m:
            rest, m0 = take_marks(m.group(3)); cap, m1 = take_marks(m.group(1)); a, w = ATTR.search(rest), WIDTH.search(rest)
            if WIDTH.sub('', ATTR.sub('', rest)).strip(): raise BookError(f'line {ln}: text after a figure: put it on its own line')
            b = _block('fig', ln, src=m.group(2), caption=cap.strip(), id=a.group(1) if a else '', width=int(w.group(1)) if w else 0)
            _merge(b['marks'], m0); _merge(b['marks'], m1); out.append(b); i += 1; continue
        m = re.match(r'^(?:Table|표)\s*:\s*(.*)$', s)
        if m and out and out[-1]['t'] == 'table' and not out[-1]['caption']:
            t, marks = take_marks(m.group(1)); a = ATTR.search(t)
            out[-1]['caption'] = ATTR.sub('', t).strip(); out[-1]['id'] = a.group(1) if a else ''; _merge(out[-1]['marks'], marks); i += 1; continue
        if re.match(r'^(-{3,}|\*{3,})$', s): out.append(_block('hr', ln)); i += 1; continue
        if s.startswith('|') and i + 1 < n and SEP.match(lines[i + 1]):
            b = _block('table', ln, caption='', id='', align=[('c' if c.startswith(':') and c.endswith(':') else 'r' if c.endswith(':') else 'l') for c in _split_row(lines[i + 1])], rows=[])
            head, mk = take_marks(lines[i]); _merge(b['marks'], mk); b['head'] = _split_row(head); j = i + 2
            while j < n and lines[j].strip().startswith('|'):
                r, mk = take_marks(lines[j]); _merge(b['marks'], mk); r = _split_row(r)
                if len(r) != len(b['head']): raise BookError(f'line {line0 + j}: table row has {len(r)} cells, the header has {len(b["head"])}')
                b['rows'].append(r); j += 1
            out.append(b); i = j; continue
        if s.startswith('>'):
            j, buf = i, []
            while j < n and lines[j].strip().startswith('>'): buf.append(re.sub(r'^\s*>\s?', '', lines[j])); j += 1
            out.append(_block('quote', ln, blocks=parse('\n'.join(buf), ln))); i = j; continue
        m = ITEM.match(l)
        if m:
            ind, ordered = len(m.group(1)), m.group(2)[0].isdigit(); b = _block('list', ln, ordered=ordered, start=int(m.group(2)[:-1]) if ordered else 1, items=[])
            j = i
            while j < n:
                m = ITEM.match(lines[j])
                if not m or len(m.group(1)) != ind or m.group(2)[0].isdigit() != ordered: break
                cind = len(m.group(1)) + len(m.group(2)) + 1; buf, k = [m.group(3)], j + 1
                while k < n:
                    x = lines[k]
                    if not x.strip():
                        nx = next((y for y in lines[k:] if y.strip()), '')
                        if len(nx) - len(nx.lstrip()) >= cind: buf.append(''); k += 1; continue
                        break
                    lead = len(x) - len(x.lstrip())
                    if lead >= min(cind, ind + 2): buf.append(x[min(lead, cind):]); k += 1; continue
                    if _starts_block(lines, k) or lead <= ind: break
                    buf.append(x.strip()); k += 1
                b['items'].append(parse('\n'.join(buf), line0 + j)); j = k
                while j < n and not lines[j].strip():       # a blank line between two items keeps the list together
                    nx = next((y for y in range(j, n) if lines[y].strip()), n)
                    m2 = ITEM.match(lines[nx]) if nx < n else None
                    if m2 and len(m2.group(1)) == ind and m2.group(2)[0].isdigit() == ordered: j = nx
                    else: break
            out.append(b); i = j; continue
        j, buf = i, []
        while j < n and lines[j].strip() and (j == i or not _starts_block(lines, j)): buf.append(lines[j].strip()); j += 1
        t, marks = take_marks('\n'.join(buf))
        if not t.strip():                                 # a line of markers alone belongs to the block above it
            if not out: raise BookError(f'line {ln}: markers with no block above them')
            _merge(out[-1]['marks'], marks)
        else:
            b = _block('p', ln, text=t.strip()); _merge(b['marks'], marks); out.append(b)
        i = j
    return out

def walk(blocks, box=()):
    """Every block in reading order with the kinds of the boxes around it: (block, ('example', ...))."""
    for b in blocks:
        yield b, box
        if b['t'] == 'box': yield from walk(b['blocks'], box + (b['kind'],))
        elif b['t'] == 'quote': yield from walk(b['blocks'], box + ('quote',))
        elif b['t'] == 'list':
            for it in b['items']: yield from walk(it, box)

def tex_text(t):
    """The numbers a formula shows, as plain text (indices such as x_1 or a_{12} are names, not data)."""
    t = re.sub(r'\\(?:text|mathrm|operatorname|label|tag|begin|end|hspace|vspace|color)\*?\{[^{}]*\}', ' ', t)
    t = t.replace('{,}', ',').replace('\\,', '').replace('\\%', '%').replace('\\!', '')
    t = re.sub(r'_\s*(\{[^{}]*\}|\\[A-Za-z]+|\w)', ' ', t)
    t = re.sub(r'(?<![\d}])\s*\^\s*(\{[^{}]*\}|\w)', ' ', t)                      # x^2: a power of a symbol, not data
    t = re.sub(r'(\d)\s*(?:\\times|\\cdot)\s*10\s*\^\s*\{?(-?\d+)\}?', r'\1e\2', t)
    return re.sub(r'\\[A-Za-z]+|[{}&\\]', ' ', t)

def plain(b, own=False):
    """Reader-visible text of one block (own=True: without nested blocks)."""
    def line(s):
        s = MATH.sub(lambda m: ' ' + tex_text(m.group(1)) + ' ', s)
        s = re.sub(r'\[\[[^\]]*\]\]', ' ', s); s = re.sub(r'\]\([^)]*\)', ']', s)
        return re.sub(r'\*\*|==|`|(?<!\w)\*|\*(?!\w)', '', s)
    t = b['t']
    if t in ('p', 'h'): return line(b['text'])
    if t == 'math': return tex_text(b['tex'])
    if t == 'fig': return line(b['caption'])
    if t == 'code': return b['text']
    if t == 'table': return '\n'.join([' | '.join(line(c) for c in r) for r in [b['head'], *b['rows']]] + [line(b['caption'])])
    if t == 'box': return line(b['title']) + ('' if own else '\n' + '\n'.join(plain(x) for x in b['blocks']))
    if t == 'quote': return '' if own else '\n'.join(plain(x) for x in b['blocks'])
    if t == 'list': return '' if own else '\n'.join(plain(x) for it in b['items'] for x in it)
    return ''

# ---------- a whole book ----------

def read_json(p, default=None):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError:
        if default is not None: return default
        raise BookError(f'missing {p}')
    except ValueError as e: raise BookError(f'{p}: not valid JSON ({e})')

def load(J, only=None):
    """{'meta', 'chapters': [{'id', 'title', 'num', 'blocks', 'sections'}], 'terms', 'inventory', 'claims', 'labels'}"""
    B = os.path.join(J, 'book')
    meta = read_json(os.path.join(B, 'book.json'))
    lang = (meta.get('lang') or 'ko').lower()   # textbooks are Korean unless asked otherwise
    L = {**LABELS['en'], **LABELS.get(lang[:2], {}), **meta.get('labels', {})}
    chs, num = [], 0
    for c in meta.get('chapters', []):
        f = os.path.join(B, c['id'] + '.md')
        numbered = c.get('numbered', True)
        num += 1 if numbered else 0
        ch = {'id': c['id'], 'num': num if numbered else 0, 'spec': c, 'written': os.path.exists(f), 'blocks': [], 'title': c.get('title', ''), 'lead': None}
        if ch['written']:
            try:
                try: blocks = parse(open(f, encoding='utf-8').read())
                except BookError as e: raise BookError(f'{c["id"]}.md {e}')
                if not blocks or blocks[0]['t'] != 'h' or blocks[0]['level'] != 1: raise BookError(f'{c["id"]}.md must start with "# chapter title"')
                if sum(b['t'] == 'h' and b['level'] == 1 for b in blocks) > 1: raise BookError(f'{c["id"]}.md has more than one "# " title')
                ch['title'] = blocks[0]['text']; ch['head'] = blocks[0]; ch['blocks'] = blocks[1:]
                if ch['blocks'] and ch['blocks'][0]['t'] == 'quote': ch['lead'] = ch['blocks'][0]; ch['blocks'] = ch['blocks'][1:]
            except BookError:
                if not only or c['id'] in only: raise      # another chapter may be half written while this one is built
        chs.append(ch)
    claims = {'claims': [], 'allow_numbers': dict(meta.get('allow_numbers', {}))}
    cd = os.path.join(B, 'claims')
    for f in sorted(os.listdir(cd)) if os.path.isdir(cd) else []:
        if f.endswith('.json'):
            d = read_json(os.path.join(cd, f)); claims['claims'] += d.get('claims', []); claims['allow_numbers'].update(d.get('allow_numbers', {}))
    book = {'dir': B, 'job': os.path.basename(J), 'meta': meta, 'lang': lang, 'labels': L, 'chapters': chs, 'claims': claims,
            'terms': read_json(os.path.join(B, 'terms.json'), {'terms': []}).get('terms', []), 'inventory': read_json(os.path.join(B, 'inventory.json'), {'pages': []}),
            'sources': read_json(os.path.join(J, 'paper', 'meta.json'), {}).get('sources') or []}      # topic jobs only
    number(book)
    if only:     # the other chapters are read for their numbers (cross-references), not printed
        for ch in chs:
            if ch['id'] not in only: ch['blocks'], ch['lead'], ch['hidden'] = [], None, True
    return book

def number(book):
    """Give chapters, sections, figures, tables, examples, equations and exercises their numbers; collect cross-reference labels."""
    L, labels, dup = book['labels'], {}, []
    def label(i, text):
        if not i: return
        if i in labels: dup.append(i)
        labels[i] = text
    for ch in book['chapters']:
        N = ch['num']; cnt = dict.fromkeys(('sec', 'fig', 'tab', 'ex', 'eq', 'q'), 0); ch['sections'] = []
        label(ch['id'], L['ch'].format(N) if N else ch['title'])
        for b, box in walk(ch['blocks']):
            t = b['t']
            key = 'sec' if t == 'h' and b['level'] == 2 else 'fig' if t == 'fig' else 'tab' if t == 'table' and b['caption'] else \
                  'eq' if t == 'math' and b['id'] else 'ex' if t == 'box' and b['kind'] == 'example' else 'q' if t == 'box' and b['kind'] == 'exercise' else ''
            if not key: continue
            cnt[key] += 1; sep = '.' if key in ('sec', 'eq') else '-'
            b['num'] = f'{N}{sep}{cnt[key]}' if N else str(cnt[key])
            b['anchor'] = b['id'] or f'{ch["id"]}-{key}{cnt[key]}'
            text = b['text'] if key == 'sec' and not N else L[key].format(b['num'])
            label(b['id'], text)
            if key == 'sec': ch['sections'].append({'id': b['id'], 'anchor': b['anchor'], 'num': b['num'] if N else '', 'title': b['text'], 'chapter': ch['id'], 'line': b['line']})
    book['refs'], book['duplicate_ids'] = labels, dup

def sections(book):
    """[(section id, chapter, [(block, box), ...])]: blocks before the first ## belong to the chapter id."""
    out = []
    for ch in book['chapters']:
        cur = (ch['id'], ch, []); out.append(cur)
        if ch['lead']: cur[2].extend((b, ('lead',)) for b, _ in walk([ch['lead']]))
        for b, box in walk(ch['blocks']):
            if b['t'] == 'h' and b['level'] == 2 and not box: cur = (b['anchor'], ch, []); out.append(cur)
            cur[2].append((b, box))
    return out

# ---------- lectures: which scene teaches which section ----------

def lecture_links(book, jobs_dir):
    """{'by_section': {id: [{'lecture', 'job', 'start', 'end', 'url'}]}, 'lectures': [...], 'problems': [(status, id, text)]}

    A lecture is any job whose script.json teaches the book. Its scenes carry "sec": "<section id>" (from that scene until
    the next one with a "sec"; "" ends the section; a list when a scene teaches several sections). For a finished video, book.json can hold the mapping instead:
    "lectures": [{"job": "id", "title": "1부", "url": "https://...", "map": {"scene id": "section id"}}].
    """
    known = {ch['id'] for ch in book['chapters']} | {s['anchor'] for ch in book['chapters'] for s in ch['sections']}
    by, lec, prob = {}, [], []
    for k, l in enumerate(book['meta'].get('lectures', [])):
        J = os.path.join(jobs_dir, l.get('job', ''))
        try: script = read_json(os.path.join(J, 'script.json')) if l.get('job') else None
        except BookError as e: prob.append(('FAIL', f'lecture {k + 1}', str(e))); continue
        if not script: prob.append(('FAIL', f'lecture {k + 1}', 'needs "job": the lecture\'s job id')); continue
        timing = {t['id']: t for t in read_json(os.path.join(J, 'build', 'timing.json'), [{}]) if t}
        mp, cur, runs, last = l.get('map') or {}, [], [], {}
        for u in mp:
            if u not in {s['id'] for s in script['scenes']}: prob.append(('FAIL', l['job'], f'map names an unknown scene {u}'))
        for s in script['scenes']:
            new = mp.get(s['id'], None) if mp else s.get('sec')
            if new is not None: cur = [x for x in (new if isinstance(new, list) else [new]) if x]
            for x in cur:
                if x not in known: prob.append(('FAIL', l['job'], f'scene {s["id"]}: no section "{x}" in the book'))
            cur = [x for x in cur if x in known]; t = timing.get(s['id'])
            for x in cur:                                    # one run per stretch of neighbouring scenes that teach the section
                r = last.get(x)
                if r is None: r = last[x] = {'sec': x, 'scenes': [], 'start': t['start'] if t else None, 'end': None}; runs.append(r)
                r['scenes'].append(s['id'])
                if t: r['end'] = t['start'] + t['dur']
            last = {x: last[x] for x in cur}
        title = l.get('title') or (script.get('title') if len(book['meta']['lectures']) > 1 else '') or ''
        info = {'job': l['job'], 'title': title, 'url': l.get('url', ''), 'timed': bool(timing), 'runs': runs}; lec.append(info)
        for r in runs: by.setdefault(r['sec'], []).append({'lecture': title, 'job': l['job'], 'start': r['start'], 'end': r['end'], 'url': info['url'], 'scenes': r['scenes']})
        if not runs: prob.append(('WARN', l['job'], 'no scene of this lecture is linked to a section ("sec" in script.json or "map" in book.json)'))
        if not timing: prob.append(('INFO', l['job'], 'no build/timing.json yet: lecture times appear after `p2v tts`'))
    return {'by_section': by, 'lectures': lec, 'problems': prob}

def clock(sec):
    s = int(sec + .5); return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60}:{s % 60:02d}'

def at_url(url, sec):
    if not url: return ''
    return url + ('&' if '?' in url else '?') + f't={int(sec)}'

# ---------- HTML ----------

JOSA_PAIRS = [('은', '는'), ('이', '가'), ('을', '를'), ('과', '와'), ('으로', '로'), ('이에요', '예요'), ('이라', '라')]   # after a final consonant / after a vowel
JOSA = r'(?:이에요|예요|(?:은|는|을|를|이|가)(?![가-힣])|(?:과|와)(?=[는도의]|[^가-힣]|$)|(?:으로|로)(?=[는도]|부터|[^가-힣]|$)|(?:이라|라)(?=[고는서면]|[^가-힣]|$))'

def josa(label, p):
    """The particle p in the form that fits the way the label is read ("식 (2.2)" ends in 이, "그림 4-3" in 삼)."""
    end = re.sub(r'[^0-9가-힣]', '', label)[-1:]
    if not p or not end: return p
    final = {'0': 21, '1': 8, '3': 16, '6': 1, '7': 8, '8': 8}.get(end, 0) if end.isdigit() else (ord(end) - 0xAC00) % 28      # 8 is ㄹ
    for closed, open_ in JOSA_PAIRS:
        if p in (closed, open_): return open_ if not final or (closed == '으로' and final == 8) else closed
    return p

class Html:
    def __init__(self, book, links=None, pages=None):
        self.b, self.L, self.links, self.pages, self.errors, self.answers = book, book['labels'], links or {'by_section': {}, 'lectures': []}, pages or {}, [], []
        self.refs_on = bool(book['meta'].get('source_refs')); self.cid = {c.get('id'): c for c in book['claims']['claims']}; self.ch = None; self.terms = {t['id']: t for t in book['terms'] if t.get('id')}

    def math(self, tex, display=False): return f'<{"div" if display else "span"} class="m" data-d="{int(display)}" data-tex="{esc(tex)}"></{"div" if display else "span"}>'

    def inline(self, s, line=0):
        keep = []
        def hold(h): keep.append(h); return f'\x00{len(keep) - 1}\x00'
        s = CODE.sub(lambda m: hold(f'<code>{esc(m.group(2))}</code>'), s)
        s = MATH.sub(lambda m: hold(self.math(m.group(1))), s)
        s = re.sub(r'\\([\\$*=|{}\[\]#_`<>~-])', lambda m: hold(esc(m.group(1))), s)
        def ref(m):
            i = m.group(1).strip()
            i2 = i if i in self.b['refs'] else i[4:] if i.startswith('sec:') and i[4:] in self.b['refs'] else i
            if i2 not in self.b['refs']: self.errors.append(f'{self.ch["id"]}.md line {line}: [[{i}]] points to nothing'); return hold(f'<b class="bad">[[{esc(i)}]]</b>')
            return hold(f'<a class="ref" href="#{esc(i2)}">{esc(self.b["refs"][i2])}</a>')
        # the number is computed here, so the Korean particle after it is chosen here too ("표 4-3으로", "표 4-2로")
        s = re.sub(r'\[\[([^\]]+)\]\](' + JOSA + ')?', lambda m: ref(m) + josa(self.b['refs'].get(m.group(1).strip()) or self.b['refs'].get(m.group(1).strip()[4:], ''), m.group(2) or ''), s)
        s = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', lambda m: hold(f'<a href="{esc(m.group(2))}">') + m.group(1) + hold('</a>'), s)
        s = esc(s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s, flags=re.S)
        s = re.sub(r'==(.+?)==', r'<mark>\1</mark>', s, flags=re.S)
        s = re.sub(r'(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*', r'<em>\1</em>', s)
        s = s.replace('\n', ' ')
        while '\x00' in s: s = re.sub(r'\x00(\d+)\x00', lambda m: keep[int(m.group(1))], s)
        return s

    def src(self, b): return f' data-src="{self.ch["id"]}:{b["line"]}"' if self.ch else ''
    def ref_tag(self, b):
        """Small source-page tag (book.json "source_refs": true)."""
        if not self.refs_on: return ''
        pg = sorted({int(self.cid[c]['page']) for c in b['marks']['c'] if str(self.cid.get(c, {}).get('page', '')).isdigit()})
        return f' <span class="src">{esc(self.L["src"].format(", ".join(map(str, pg))))}</span>' if pg else ''

    def lec_tag(self, sid):
        out = []
        for r in self.links['by_section'].get(sid, []):
            when = f'{clock(r["start"])}–{clock(r["end"])}' if r['start'] is not None else ''
            t = ' '.join(x for x in (self.L['lecture'], r['lecture'], when) if x)
            out.append(f'<a class="lec" href="{esc(at_url(r["url"], r["start"] or 0))}">{esc(t)}</a>' if r['url'] else f'<span class="lec">{esc(t)}</span>')
        return f'<div class="lecs">{"".join(out)}</div>' if out else ''

    def figure(self, b):
        p = os.path.normpath(os.path.join(self.b['dir'], b['src']))
        if not p.startswith(os.path.normpath(self.b['dir']) + os.sep): self.errors.append(f'{self.ch["id"]}.md line {b["line"]}: figure outside the book folder: {b["src"]}'); return ''
        if not os.path.exists(p): self.errors.append(f'{self.ch["id"]}.md line {b["line"]}: missing figure {b["src"]}'); return f'<b class="bad">{esc(b["src"])}</b>'
        if p.lower().endswith('.svg'):
            s = open(p, encoding='utf-8').read(); s = re.sub(r'<\?xml.*?\?>|<!DOCTYPE.*?>|<!--.*?-->|<script.*?</script>', '', s, flags=re.S | re.I).strip()
            pre = re.sub(r'\W', '-', b['anchor']) + '-'                       # ids (arrow heads, clips) must stay unique in one page
            s = re.sub(r'\bid="([^"]+)"', lambda m: f'id="{pre}{m.group(1)}"', s); s = re.sub(r'url\(#([^)]+)\)', lambda m: f'url(#{pre}{m.group(1)})', s)
            return re.sub(r'(href=")#', rf'\g<1>#{pre}', s)
        import base64
        ext = {'.png': 'png', '.jpg': 'jpeg', '.jpeg': 'jpeg'}.get(os.path.splitext(p)[1].lower())
        if not ext: self.errors.append(f'{self.ch["id"]}.md line {b["line"]}: use svg, png or jpg figures'); return ''
        return f'<img src="data:image/{ext};base64,{base64.b64encode(open(p, "rb").read()).decode()}" alt="{esc(b["caption"])}">'

    def block(self, b):
        t, src, inl = b['t'], self.src(b), lambda s: self.inline(s, b['line'])
        anchors = ''.join(f'<a class="anchor" id="def-{esc(d)}"></a>' for d in b['marks']['def'])
        if t == 'p': return f'<p{src}>{anchors}{inl(b["text"])}{self.ref_tag(b)}</p>'
        if t == 'h':
            if b['level'] == 2:
                num = f'<span class="num">{b["num"]}</span>' if self.ch['num'] else ''
                return f'<h2 id="{esc(b["anchor"])}"{src}>{num}{inl(b["text"])}</h2>{self.lec_tag(b["anchor"])}'
            return f'<h{b["level"]}{src}>{anchors}{inl(b["text"])}</h{b["level"]}>'
        if t == 'math':
            n = f'<span class="eqn">({b["num"]})</span>' if b['id'] else ''
            return f'<div class="eq"{src}{" id=" + chr(34) + esc(b["id"]) + chr(34) if b["id"] else ""}>{anchors}{self.math(b["tex"], True)}{n}</div>'
        if t == 'code': return f'<pre{src}><code>{esc(b["text"])}</code></pre>'
        if t == 'hr': return '<hr>'
        if t == 'quote': return f'<blockquote{src}>{self.blocks(b["blocks"])}</blockquote>'
        if t == 'fig':
            style = f' style="width:{b["width"]}%"' if b['width'] else ''
            return f'<figure id="{esc(b["anchor"])}"{src}><div class="pic"{style}>{self.figure(b)}</div><figcaption>{anchors}<b>{esc(self.L["fig"].format(b["num"]))}</b> {inl(b["caption"])}{self.ref_tag(b)}</figcaption></figure>'
        if t == 'table':
            al = {'l': '', 'c': ' class="c"', 'r': ' class="r"'}; al = [al[a] for a in b['align']] + [''] * len(b['head'])
            cap = f'<caption>{anchors}<b>{esc(self.L["tab"].format(b["num"]))}</b> {inl(b["caption"])}{self.ref_tag(b)}</caption>' if b['caption'] else ''
            row = lambda r, tag: '<tr>' + ''.join(f'<{tag}{al[i]}>{inl(c)}</{tag}>' for i, c in enumerate(r)) + '</tr>'
            cls = 'long' if len(b['rows']) > 14 else 'short'
            idattr = f' id="{esc(b["anchor"])}"' if b['caption'] else ''
            return f'<table class="{cls}"{idattr}{src}>{cap}<thead>{row(b["head"], "th")}</thead><tbody>{"".join(row(r, "td") for r in b["rows"])}</tbody></table>'
        if t == 'list':
            items = []
            for it in b['items']:
                first = it[0] if it else None
                if first and first['t'] == 'p':
                    a = ''.join(f'<a class="anchor" id="def-{esc(d)}"></a>' for d in first['marks']['def'])
                    items.append(f'<li>{a}{self.inline(first["text"], first["line"])}{self.ref_tag(first)}{self.blocks(it[1:])}</li>')
                else: items.append(f'<li>{self.blocks(it)}</li>')
            tag = 'ol' if b['ordered'] else 'ul'
            st = f' start="{b["start"]}"' if b['ordered'] and b['start'] != 1 else ''
            return f'<{tag}{st}{src}>{"".join(items)}</{tag}>'
        if t == 'box':
            k = b['kind']; name = self.L[k]
            if k == 'example': name = self.L['ex'].format(b['num'])
            if k == 'exercise': name = self.L['q'].format(b['num'])
            title = f' <span class="bt">{inl(b["title"])}</span>' if b['title'] else ''
            idattr = f' id="{esc(b["anchor"])}"' if b.get('anchor') else ''
            inner = b['blocks']
            if k == 'exercise':
                for x in inner:
                    if x['t'] == 'box' and x['kind'] == 'answer': self.answers.append((self.ch, b, x))
                inner = [x for x in inner if not (x['t'] == 'box' and x['kind'] == 'answer')]
            size = sum(len(plain(x)) for x in inner) + 220 * sum(x['t'] in ('fig', 'table', 'math', 'code') for x in inner)
            return f'<div class="box {k}{" whole" if size < 900 else ""}"{idattr}{src}><div class="bh">{anchors}<span class="bk">{esc(name)}</span>{title}{self.ref_tag(b)}</div>{self.blocks(inner)}</div>'
        raise BookError(f'cannot render {t}')

    def blocks(self, bs): return ''.join(self.block(b) for b in bs)
    def pg(self, i): return f'<span class="pg">{self.pages.get(i, "000")}</span>'

    def used_pages(self):
        """Joined pages behind the one chapter of a split book (its points and claims); None for a whole book."""
        if not self.b.get('part'): return None
        ch = next(c for c in self.b['chapters'] if not c.get('hidden')); ids = set(ch['spec'].get('points', [])); out = set()
        for t in self.b['inventory'].get('topics', []):
            for p in t.get('points', []):
                if p['id'] in ids: out |= set(p.get('pages', []))
        for b, _ in walk(ch['blocks'] + ([ch['lead']] if ch['lead'] else [])):
            for c in b['marks']['c']:
                c = self.cid.get(c, {}); out |= set(c.get('pages', [])) | ({int(c['page'])} if str(c.get('page', '')).isdigit() else set())
        return out

    def source_list(self):
        """What a book made from a topic rests on: one entry per document, with the pages that were used."""
        docs, L = {}, self.L
        used = self.used_pages()
        for s in self.b['sources']:
            pp = [o for k, o in enumerate(s['orig_pages']) if used is None or s['pages'][0] + k in used]      # joined page -> page of the document
            if pp: docs.setdefault(s['origin'], {**s, 'orig_pages': []})['orig_pages'] += pp
        def row(s):
            who = ', '.join(s.get('authors') or []) if len(s.get('authors') or []) < 4 else s['authors'][0] + ' et al.'
            url = s.get('url', ''); link = f' <small><a href="{esc(url)}">{esc(url)}</a></small>' if url and s['title'] else ''
            rest = [who, str(s.get('date') or ''), L['pp'].format(compact(sorted(s['orig_pages']))) if s['kind'] != 'web' else L['read'].format(s.get('accessed', '')), s['license'] if s.get('license', 'unknown') != 'unknown' else '']
            return f'<li><b>{esc(s["title"] or url)}</b>{link}<br><small>{esc(" · ".join(x for x in rest if x))}</small></li>'
        return '<ol class="sources">' + ''.join(row(s) for s in docs.values()) + '</ol>'

    def document(self, css):
        m, L, chs = self.b['meta'], self.L, [c for c in self.b['chapters'] if not c.get('hidden') and (c['blocks'] or c.get('head'))]
        body, pagecss = [], []
        lvl = m.get('reader') or m.get('level', ''); one = self.inline(m.get('one_line', '')); top, name, sub = m.get('series', ''), esc(m.get('title', '')), m.get('subtitle', '')
        if self.b.get('part') and chs:                      # one chapter as its own PDF: the cover names the chapter
            c = self.ch = chs[0]; top, name, sub = ' · '.join(x for x in (top, m.get('title', '')) if x), self.inline(c['title'], 1), L['part'].format(c['num']) if c['num'] else ''
            one = self.inline(' '.join(b['text'] for b in c['lead']['blocks'] if b['t'] == 'p'), 1) if c['lead'] else ''
        body.append(f'<section class="cover"><div class="ck">{esc(top)}</div><h1>{name}</h1><p class="sub">{esc(sub)}</p>'
                    f'<div class="rule"></div><p class="one">{one}</p><dl><dt>{esc(L["level"])}</dt><dd>{esc(lvl)}</dd></dl><div class="credit">{esc(m.get("credit", ""))}</div></section>')
        parts, extra = [], []
        for ch in chs:
            self.ch = ch; num = f'<div class="cn">{esc(L["ch"].format(ch["num"]))}</div>' if ch['num'] else ''
            lead = f'<div class="lead">{self.blocks(ch["lead"]["blocks"])}</div>' if ch['lead'] else ''
            parts.append(f'<section class="ch" style="page:{ch["id"]}"><header>{num}<h1 id="{esc(ch["id"])}" data-src="{ch["id"]}:1">{self.inline(ch["title"], 1)}</h1>{lead}{self.lec_tag(ch["id"])}</header>{self.blocks(ch["blocks"])}</section>')
            run = (L['ch'].format(ch['num']) + '  ' if ch['num'] else '') + re.sub(r'[*=`$]', '', ch['title'])
            pagecss.append((ch['id'], run))
        toc = []
        for ch in chs:
            t = (f'<span class="tn">{esc(L["ch"].format(ch["num"]))}</span>' if ch['num'] else '') + self.inline(ch['title'], 1)
            toc.append(f'<a class="t1" href="#{esc(ch["id"])}"><span>{t}</span><i></i>{self.pg(ch["id"])}</a>')
            toc += [f'<a class="t2" href="#{esc(s["anchor"])}"><span>{("<span class=tn>" + s["num"] + "</span>") if s["num"] else ""}{self.inline(s["title"], s["line"])}</span><i></i>{self.pg(s["anchor"])}</a>' for s in ch['sections']]
        if self.answers:
            rows = []
            for ch, q, a in self.answers:
                self.ch = ch; rows.append(f'<div class="ans"><a class="qn" href="#{esc(q["anchor"])}">{esc(L["q"].format(q["num"]))}</a>{self.blocks(a["blocks"])}</div>')
            extra.append(('answers', L['answers'], ''.join(rows)))
        defs = [t for t in self.b['terms'] if t.get('def') and not t.get('hide')]
        where = {}
        for ch in chs:
            for b, _ in walk(ch['blocks']):
                for d in b['marks']['def']: where.setdefault(d, ch['id'])
        if self.b.get('part'): defs = [t for t in defs if t['id'] in where]
        if defs:
            row = lambda t: (f'<tr><td><b>{self.inline(t["term"])}</b>{"<br><small>" + esc(t["gloss"]) + "</small>" if t.get("gloss") else ""}</td><td>{self.inline(t["def"])}</td>'
                             f'<td class="r">' + (f'<a href="#def-{esc(t["id"])}">{self.pg("def-" + t["id"])}</a>' if t['id'] in where else '') + '</td></tr>')
            self.ch = chs[0] if chs else None
            extra.append(('glossary', L['glossary'], f'<table class="long gloss"><thead><tr><th>{esc(L["term"])}</th><th>{esc(L["meaning"])}</th><th class="r">{esc(L["page"])}</th></tr></thead><tbody>'
                          + ''.join(row(t) for t in sorted(defs, key=lambda t: t['term'].lower())) + '</tbody></table>'))
        if self.links['lectures']:
            no = self.b['meta'].get('no_lecture', {}); rows = []
            for ch in chs:
                for i, name, num in [(ch['id'], ch['title'], L['ch'].format(ch['num']) if ch['num'] else '')] + [(s['anchor'], s['title'], s['num']) for s in ch['sections']]:
                    rs = self.links['by_section'].get(i, [])
                    if not rs and (i == ch['id'] or i not in no): continue
                    cell = '<br>'.join(esc(' '.join(x for x in (r['lecture'], f'{clock(r["start"])}–{clock(r["end"])}' if r['start'] is not None else '') if x)) for r in rs) or f'<small>{esc(L["nolecture"])}</small>'
                    rows.append(f'<tr><td><a href="#{esc(i)}">{esc(num)}</a></td><td>{self.inline(name)}</td><td>{cell}</td></tr>')
            if rows: extra.append(('lectures', L['lectures'], f'<table class="long wide"><thead><tr><th></th><th>{esc(L["section"])}</th><th>{esc(L["time"])}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'))
        if self.b['sources']: extra.append(('sources', L['sources'], self.source_list()))
        for i, name, h in extra:
            toc.append(f'<a class="t1" href="#{i}"><span>{esc(name)}</span><i></i>{self.pg(i)}</a>')
        if extra: pagecss.append(('backmatter', '  ·  '.join(name for _, name, _ in extra)))
        body.append(f'<section class="toc"><h1 id="toc">{esc(L["toc"])}</h1>{"".join(toc)}</section>')
        body += parts + [f'<section class="ch extra" style="page:backmatter"><header><h1 id="{i}">{esc(name)}</h1></header>{h}</section>' for i, name, h in extra]
        q = lambda s: '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '"'
        pages = '\n'.join(f'@page {i} {{ @top-left {{ content: {q(run)}; }} @bottom-center {{ content: counter(page); }} }}' for i, run in pagecss)
        return (f'<!doctype html><html lang="{esc(self.b["lang"])}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{esc(m.get("title", "") + (" " + sub if self.b.get("part") else ""))}</title>'
                f'<!--KATEX--><style>{css}\n{pages}</style></head><body><main>{"".join(body)}</main></body></html>')
