#!/usr/bin/env python3
"""What a verification round has to look at (used by `p2v verify`; standard library only).

    python3 scripts/verify_scope.py <job> [--scenes a,b,c] [--full] [--out VERIFY.md]
    python3 scripts/verify_scope.py <job> --book [--scenes ch01,ch02]      the textbook: sections take the place of scenes

Round 1 (or --full, or when the last round left no finished report) is a full verification. Every later round is a
re-check: the previous report is archived to build/verify_rounds/ and copied to the output file as the starting point,
and build/verify_delta.md lists only what the verifier has to look at again:
  * the previous round's findings that were not `ok` (each must be re-checked)
  * scenes whose script.json entry changed, that are new, that use a changed claim, or whose scene file changed
  * the claims, script sentences and preview sheets of those scenes
Unchanged scenes keep their rows from the previous report. The snapshot of this round is stored in
build/verify_state.json (per scope), so the next round compares against what this verifier saw.
Prints a JSON summary: {round, mode, out, previous, delta, changed_scenes, sheets}.
"""
import argparse, hashlib, json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2v_paths import JOBS  # noqa: E402

h = lambda o: hashlib.sha1(json.dumps(o, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
snap_src = [{}]   # scene source of the current snapshot (not stored in the state file)
DEF = re.compile(r'^export\s+(?:const|let|function|async\s+function)\s+(\w+)', re.M)

def snapshot(J, scope_ids):
    script = json.load(open(os.path.join(J, 'script.json'), encoding='utf-8'))
    try: claims = json.load(open(os.path.join(J, 'claims.json'), encoding='utf-8'))
    except FileNotFoundError: claims = {}
    scenes = {s['id']: h(s) for s in script['scenes'] if not scope_ids or s['id'] in scope_ids}
    cl = claims.get('claims', claims if isinstance(claims, list) else [])
    claim_h = {c.get('id', str(i)): h(c) for i, c in enumerate(cl)}
    used = {}
    for i, c in enumerate(cl):
        for u in c.get('used_in', []) or []:
            used.setdefault(str(u).split('.')[0], []).append(c.get('id', str(i)))
    # Each scene factory's source (from its `export` to the next one) is hashed on its own, so editing one scene does
    # not mark the whole file as changed. Everything else in a file (imports, helpers) is that file's shared part.
    files, defines, blocks, helpers, srcs, imports = {}, {}, {}, {}, {}, {}
    for f in sorted(os.listdir(J)):
        if f.endswith(('.js', '.mjs')):
            src = open(os.path.join(J, f), encoding='utf-8').read()
            ms = list(DEF.finditer(src))
            defines[f] = [m.group(1) for m in ms]
            imports[f] = re.findall(r"from\s+['\"]\./([\w.-]+)['\"]", src)
            for i, m in enumerate(ms):
                body = src[m.start():ms[i + 1].start() if i + 1 < len(ms) else len(src)]
                if m.group(1) in scenes: blocks[m.group(1)] = h(body); srcs[m.group(1)] = body
                else: helpers[m.group(1)] = h(body)              # exported helper (box, chap, CH ...)
            files[f] = h(src[:ms[0].start()] if ms else src)     # imports and private code before the first export
    snap_src[0] = srcs
    return {'scenes': scenes, 'claims': claim_h, 'used': used, 'files': files, 'defines': defines, 'blocks': blocks, 'helpers': helpers, 'imports': imports,
            'allow': h(claims.get('allow_numbers', {})) if isinstance(claims, dict) else ''}, script, cl

def snapshot_book(J, chapters):
    """The same record for the textbook: one entry per section (its Markdown, its figures, the claims it cites)."""
    from bookmd import load, sections
    book = load(J); texts, used, hashes = {}, {}, {}
    for ch in book['chapters']:
        if not ch['written'] or (chapters and ch['id'] not in chapters): continue
        src = open(os.path.join(book['dir'], ch['id'] + '.md'), encoding='utf-8').read().split('\n')
        starts = [(ch['id'], 1)] + [(s['anchor'], s['line']) for s in ch['sections']]
        for k, (sid, a) in enumerate(starts):
            texts[sid] = '\n'.join(src[a - 1:starts[k + 1][1] - 1 if k + 1 < len(starts) else None]).strip()
    for sid, ch, items in sections(book):
        if sid not in texts: continue
        figs = [os.path.join(book['dir'], b['src']) for b, _ in items if b['t'] == 'fig']
        used[sid] = sorted({c for b, _ in items for c in b['marks']['c']})
        hashes[sid] = h([texts[sid]] + [open(f, 'rb').read().hex() for f in figs if os.path.exists(f)])
    cl = book['claims']['claims']
    return {'scenes': hashes, 'claims': {c.get('id', ''): h(c) for c in cl}, 'used': used, 'files': {}, 'defines': {}, 'blocks': {}, 'helpers': {}, 'imports': {},
            'allow': h([book['claims']['allow_numbers'], {k: v for k, v in book['meta'].items() if k != 'lectures'}, book['terms'], book['inventory']])}, texts, cl

def book_changes(J):
    """What differs between the textbook now and the text the last whole-book report judged; None if that text was not recorded."""
    try:
        with open(os.path.join(J, 'build', 'verify_state.json'), encoding='utf-8') as f: st = json.load(f)['book:all']
        with open(os.path.join(J, 'VERIFY_BOOK.md'), encoding='utf-8') as f: seen = int(re.match(r'\s*round:\s*(\d+)', f.read()).group(1))
    except (FileNotFoundError, ValueError, KeyError, AttributeError): return None
    old = st['snap'] if seen == st['round'] else st.get('base') if seen == st['round'] - 1 else None     # a round that was only announced
    if not old: return None
    new = snapshot_book(J, [])[0]
    out = [k for part in ('scenes', 'claims') for k in {**old[part], **new[part]} if old[part].get(k) != new[part].get(k)]
    return sorted(out) + (['book.json, terms.json or inventory.json'] if old['allow'] != new['allow'] else [])

def open_findings(report):
    """Table rows of a VERIFY.md whose verdict is not ok (the rows the next round must re-check)."""
    rows = []
    for line in open(report, encoding='utf-8'):
        if line.startswith('|') and not re.match(r'^\|\s*-', line):
            cells = [c.strip().lower() for c in line.strip().strip('|').split('|')]
            if 'verdict' in cells: continue                  # header row
            if len(cells) >= 3 and not any(c in ('ok', 'pass', 'carried over') or c.startswith('ok ') for c in cells[1:4]):
                rows.append(line.rstrip())
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('job'); ap.add_argument('--scenes', default=''); ap.add_argument('--full', action='store_true')
    ap.add_argument('--out', default=''); ap.add_argument('--book', action='store_true')
    a = ap.parse_args()
    J = os.path.join(JOBS, a.job); B = os.path.join(J, 'build'); os.makedirs(B, exist_ok=True)
    ids = [x.strip() for x in a.scenes.split(',') if x.strip()]
    key = ids[0] if ids else 'all'
    out = a.out or (f'VERIFY_{"BOOK_" if a.book else ""}{key}.md' if ids else 'VERIFY_BOOK.md' if a.book else 'VERIFY.md')
    if a.book: key = 'book:' + key
    state_f = os.path.join(B, 'verify_state.json')
    try: state = json.load(open(state_f, encoding='utf-8'))
    except (FileNotFoundError, ValueError): state = {}
    prev = state.get(key)
    snap, script, claims = snapshot_book(J, ids) if a.book else snapshot(J, ids)
    rnd = (prev or {}).get('round', 0) + 1
    report = os.path.join(J, out)
    seen = re.match(r'\s*round:\s*(\d+)', open(report, encoding='utf-8').read()) if os.path.exists(report) else None
    if prev and prev.get('base') and seen and int(seen.group(1)) < prev['round'] and not a.full:
        # The last brief was never carried out (the report is still from an earlier round): repeat that round against the
        # same snapshot, so changes made before it stay in the delta.
        rnd, prev = prev['round'], {'round': prev['round'] - 1, 'snap': prev['base']}
    finished = os.path.exists(report) and re.search(r'overall:\s*(PASS|FIX-AND-RERUN|BLOCKED)', open(report, encoding='utf-8').read())
    mode = 'full' if a.full or not prev or not finished else 'recheck'
    summary = {'round': rnd, 'mode': mode, 'out': out, 'previous': None, 'delta': None, 'changed_scenes': [], 'sheets': []}

    if mode == 'recheck':
        arch = os.path.join(B, 'verify_rounds'); os.makedirs(arch, exist_ok=True)
        previous = os.path.join(arch, f'{out[:-3]}_round{rnd - 1}.md')
        shutil.copyfile(report, previous)                    # the report stays in place as the starting point
        old = prev['snap']
        changed_claims = {c for c, v in snap['claims'].items() if old['claims'].get(c) != v}
        changed_files = {f for f, v in snap['files'].items() if old['files'].get(f) != v}
        scene_file = {n: f for f, names in snap['defines'].items() for n in names if n in snap['scenes']}
        # a changed preamble reaches every file that imports it (directly or through re-exports)
        reach, grew = set(changed_files), True
        while grew:
            grew = False
            for f, imps in snap['imports'].items():
                if f not in reach and reach & set(imps): reach.add(f); grew = True
        shared = sorted(changed_files)
        changed_helpers = [n for n, v in snap['helpers'].items() if old.get('helpers', {}).get(n) != v]
        uses = lambda s: any(re.search(r'\b%s\b' % re.escape(n), snap_src[0].get(s, '')) for n in changed_helpers)
        changed = [s for s in snap['scenes'] if old['scenes'].get(s) != snap['scenes'][s]
                   or changed_claims & set(snap['used'].get(s, []))
                   or old.get('blocks', {}).get(s) != snap['blocks'].get(s)
                   or scene_file.get(s) in reach or uses(s)]
        findings = open_findings(previous)
        idx = {}
        try: idx = json.load(open(os.path.join(B, 'preview_index.json'), encoding='utf-8'))
        except (FileNotFoundError, ValueError): pass
        look = set(changed)
        sheets = sorted(f for f, sc in idx.items() if look & set(sc))
        by_id = {} if a.book else {s['id']: s for s in script['scenes']}; unit = 'section' if a.book else 'scene'
        cl_by = {c.get('id', str(i)): c for i, c in enumerate(claims)}
        lines = [f'# Re-check, round {rnd} (previous report: build/verify_rounds/{os.path.basename(previous)})', '',
                 f'Open findings from round {rnd - 1} (re-check every one; fixed -> `ok (fixed in round {rnd})`):', '']
        lines += findings or ['(none)']
        lines += ['', f'Changed {unit}s ({len(changed)}): ' + (', '.join(changed) or 'none')]
        if shared: lines += [f'Imports or private code changed in: {", ".join(shared)} (scenes in files that use it are listed as changed).']
        if changed_helpers: lines += [f'Changed helpers: {", ".join(changed_helpers)} (scenes that call them are listed as changed).']
        if snap['allow'] != old.get('allow'): lines += ['book.json, terms.json, inventory.json or allow_numbers changed: check what changed there.' if a.book else
                                                        'claims.json allow_numbers changed: check every new entry\'s reason.']
        lines += ['Pages to open: the build/book/sheet_*.jpg that show the changed sections (page numbers: build/book/sections.json)', ''] if a.book else [f'Preview sheets to open: {", ".join(sheets) or "none (no build/preview_index.json: open the sheets of the changed scenes)"}', '']
        for s in changed:
            lines += [f'## section {s}', '~~~~markdown', script[s], '~~~~'] if a.book else \
                     [f'## scene {s}' + (f' ({scene_file[s]})' if s in scene_file else ''), '```json', json.dumps(by_id[s], ensure_ascii=False, indent=1), '```']
            cs = [cl_by[c] for c in snap['used'].get(s, []) if c in cl_by]
            if cs: lines += ['claims used here:', '```json', json.dumps(cs, ensure_ascii=False, indent=1), '```']
        delta = os.path.join(B, 'verify_book_delta.md' if a.book else 'verify_delta.md')
        open(delta, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        summary.update(previous=os.path.relpath(previous, J), delta=os.path.relpath(delta, J), changed_scenes=changed, sheets=sheets)

    state[key] = {'round': rnd, 'snap': snap, **({'base': prev['snap']} if mode == 'recheck' else {})}
    json.dump(state, open(state_f, 'w', encoding='utf-8'), ensure_ascii=False)
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == '__main__':
    main()
