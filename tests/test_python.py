#!/usr/bin/env python3
"""Regression tests for the Python side (standard library only; no tools needed).

    python3 tests/test_python.py        (or: ./p2v test)
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from check_claims import nums, spoken_numbers  # noqa: E402
from fetch_paper import parse_id, source_kind, slug_id  # noqa: E402
from ko_numbers import spell, sino, native  # noqa: E402

P2V = os.path.join(ROOT, 'p2v')


def make_job(base, name, paper, scenes, claims, allow=None, js=None, onscreen=None, transcribed=None):
    J = os.path.join(base, name)
    os.makedirs(os.path.join(J, 'paper'))
    with open(os.path.join(J, 'paper', 'paper.txt'), 'w', encoding='utf-8') as f: f.write(paper if paper.startswith('\n=== page') else '=== page 1 ===\n' + paper)
    if transcribed is not None:
        with open(os.path.join(J, 'paper', 'transcribed.txt'), 'w', encoding='utf-8') as f: f.write(transcribed)
    with open(os.path.join(J, 'script.json'), 'w', encoding='utf-8') as f: json.dump({'scenes': scenes}, f)
    with open(os.path.join(J, 'claims.json'), 'w', encoding='utf-8') as f: json.dump({'claims': claims, 'allow_numbers': allow or {}}, f)
    if js is not None:
        with open(os.path.join(J, 'scenes.js'), 'w', encoding='utf-8') as f: f.write(js)
    if onscreen is not None:
        os.makedirs(os.path.join(J, 'build'), exist_ok=True)
        with open(os.path.join(J, 'build', 'onscreen.json'), 'w', encoding='utf-8') as f: json.dump({'items': onscreen}, f)
    return J


def check(base, name):
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'check_claims.py'), name],
                       env={**{k: v for k, v in os.environ.items() if not k.startswith('P2V_')}, 'P2V_JOBS': base},
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


QUOTE = {'id': 'c1', 'kind': 'quote', 'text': 'accuracy 60.9', 'quote': 'Our method reaches 60.9 accuracy', 'used_in': ['a.0']}
PAPER = ('Our method reaches 60.9 accuracy. The dataset has 42 scenes.\nTable 2: Main results.\nOurs     60.9    41.2\n'
         'Table 5: Other results.\nBaseline   77.7\n')


class DeckReferences(unittest.TestCase):
    def test_only_lectures_and_only_real_references(self):
        from check_claims import deck_references
        script = {'scenes': [{'id': 'a', 's': [['슬라이드 4를 보면', '여기를 보면'], ['The slider moves.', 'It slides 3 ways.'], ['As the slide says', 'x']]}]}
        with tempfile.TemporaryDirectory() as J:
            self.assertEqual(deck_references(J, script), [])
            os.makedirs(os.path.join(J, 'paper')); mp = os.path.join(J, 'paper', 'meta.json')
            def meta(t):
                with open(mp, 'w', encoding='utf-8') as f: json.dump({'doc_type': t}, f)
            meta('paper'); self.assertEqual(deck_references(J, script), [])
            meta('slides')
            self.assertEqual([w for w, _ in deck_references(J, script, [('on screen a', '강의 자료 12쪽'), ('on screen a', '정리')])], ['a.0', 'a.2', 'on screen a'])
            self.assertEqual(deck_references(J, {**script, 'style': {'deckVisible': True}}), [])


class Numbers(unittest.TestCase):
    def test_tokens(self):
        cases = {
            '-3 and 3': ['-3', '3'], '1e-3': ['1e-3'], '10^3': ['10^3'], '10^{-4}': ['10^-4'],
            '2-3 range': ['2', '3'], '(\u22128.5%)': ['-8.5'], '+10.07 points': ['10.07'],
            '142센티미터': ['142'], '1,000 and 1,2': ['1000', '1,2'], 'v2 3D 60.9.': ['60.9'], '67.0%': ['67'], '1-D slice': [], '0.50': ['0.5'], '1.000': ['1.000'], '10.0x': ['10'],
            '\u2460 Intro \u246a Limits': [], '\u03a3m(3,4,5,6,7)': ['3', '4', '5', '6', '7'], '1,234,567': ['1234567'],
        }
        for s, want in cases.items():
            self.assertEqual(nums(s), want, s)


    def test_spoken(self):
        cases = {'sixty point nine': ['60.9'], 'forty-seven percent': ['47'], 'two hundred and twelve': ['212'],
                 'one model': [], 'measure-zero set': [], 'three, one-hundred-eighty degree': ['3', '180'],
                 'twenty twenty six': ['2026'], 'nineteen ninety': ['1990'], 'zero point four two': ['0.42'],
                 'point five': ['0.5'], 'one hundred and one': ['101'], 'a thousand': ['1000'],
                 'three hundred thousand': ['300000'], 'two point zero five': ['2.05'], 'one of the two': ['2'],
                 'twelve three': ['12', '3'], 'forty five': ['45']}
        for s, want in cases.items():
            self.assertEqual(spoken_numbers(s), want, s)


class KoreanNumbers(unittest.TestCase):
    def test_sino(self):
        for n, want in [(0, '영'), (10, '십'), (16, '십육'), (100, '백'), (1111, '천백십일'), (10000, '만'),
                        (500000, '오십만'), (100000000, '일억'), (2026, '이천이십육'), (110000, '십일만')]:
            self.assertEqual(sino(n), want, n)

    def test_native(self):
        self.assertEqual([native(n) for n in (1, 3, 4, 20, 21, 99)], ['한', '세', '네', '스무', '스물한', '아흔아홉'])

    def test_sentences(self):
        for text, want in [
            ('0이면', '영이면'), ('3개', '세 개'), ('500,000개', '오십만 개'), ('1번째, 11번째', '첫 번째, 열한 번째'),
            ('16비트', '십육 비트'), ('3.14', '삼 점 일사'), ('50%', '오십 퍼센트'), ('-3이에요', '마이너스 삼이에요'),
            ('3개월', '삼 개월'), ('5번 레지스터', '오 번 레지스터'), ('3번 반복', '세 번 반복'), ('4장에서', '사 장에서'),
            ('2대1', '이 대 일'), ('1~3', '일에서 삼'), ('2^10', '이의 십 제곱'), ('1/4', '사 분의 일'), ('0010', '영 영 일 영'),
            ('LC-3와 x86', 'LC-3와 x86'), ('R3에 0, 1', 'R3에 영, 일'), ('20개, 21명', '스무 개, 스물한 명'),
            ('설명 없음', '설명 없음'),
        ]:
            self.assertEqual(spell(text), want, text)


class ArxivIds(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_id('https://arxiv.org/abs/2610.35607v2?context=cs'), ('2610.35607', 'v2', '2610.35607'))
        self.assertEqual(parse_id('arXiv:2609.30404'), ('2609.30404', '', '2609.30404'))
        self.assertEqual(parse_id('hep-th/9901001')[2], 'hep-th_9901001')
        self.assertEqual(parse_id('https://arxiv.org/pdf/math.GT/0309136v1')[2], 'math.GT_0309136')
        self.assertIsNone(parse_id('12610.303401'))
        self.assertIsNone(parse_id('hello'))


class Checker(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix='p2vtest-')

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def run_job(self, **kw):
        make_job(self.base, 'j', kw.pop('paper', PAPER), kw.pop('scenes'), kw.pop('claims', [QUOTE]), **kw)
        return check(self.base, 'j')

    def test_clean_job_passes(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 60.9.', 'It reaches 60.9.']]}])
        self.assertEqual(code, 0, out); self.assertIn('FAIL 0  WARN 0', out)

    def test_unsourced_subtitle_number(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 70.1.', 'It reaches 70.1.']]}])
        self.assertIn('num 70.1', out)

    def test_narration_number(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 60.9.', 'It reaches 61.9.']]}])
        self.assertIn('num 61.9', out)

    def test_sign_matters(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It drops -60.9.', 'x']]}])
        self.assertIn('num -60.9', out)

    def test_onscreen_number(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['ok', 'ok']]}], js='export default {};',
                                 onscreen=[{'text': 'Ours 99.5', 'scene': 'a'}])
        self.assertIn('num 99.5', out)

    def test_empty_quote_fails(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['ok', 'ok']]}],
                                 claims=[{'id': 'c1', 'kind': 'quote', 'text': 'x', 'quote': ''}])
        self.assertEqual(code, 1); self.assertIn('too short', out)

    def test_table_value_must_stand_alone(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['ok', 'ok']]}],
                                 claims=[{'id': 'c1', 'kind': 'table', 'text': 'x', 'table': 'Table 2', 'row': 'Ours', 'values': ['60']}])
        self.assertEqual(code, 1)

    def test_failed_claim_does_not_cover(self):
        bad = {'id': 'c2', 'kind': 'quote', 'text': 'speed 70', 'quote': 'this sentence is not in the paper'}
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['70 times faster', 'x']]}], claims=[QUOTE, bad])
        self.assertIn('num 70', out)

    def test_spoken_number_checked(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 60.9.', 'It reaches sixty one point nine.']]}])
        self.assertIn('num 61.9', out)

    def test_spoken_number_matches_digits(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 60.9.', 'It reaches sixty point nine.']]}])
        self.assertIn('FAIL 0  WARN 0', out)

    def test_number_must_belong_to_sentence_claim(self):
        other = {'id': 'c2', 'kind': 'quote', 'text': '42 scenes', 'quote': 'The dataset has 42 scenes', 'used_in': ['a.0']}
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['It reaches 60.9.', 'x'], ['Accuracy is 42% higher.', 'x']]}],
                                 claims=[QUOTE, other])
        self.assertIn('not by one whose used_in lists a.1', out)

    def test_table_value_from_other_table_fails(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['ok', 'ok']]}],
                                 claims=[{'id': 'c1', 'kind': 'table', 'text': 'x', 'table': 'Table 2', 'row': 'Baseline', 'values': ['77.7']}])
        self.assertEqual(code, 1, out)

    def test_roman_caption_scope(self):
        paper = 'TABLE I: First.\nOurs 11.1\nTABLE II: Second.\nBaseline 22.2\n'
        code, out = self.run_job(paper=paper, scenes=[{'id': 'a', 's': [['ok', 'ok']]}],
                                 claims=[{'id': 'c1', 'kind': 'table', 'text': 'x', 'table': 'TABLE I', 'row': 'Baseline', 'values': ['22.2']}])
        self.assertEqual(code, 1, out)

    def test_duplicate_ids_fail(self):
        code, out = self.run_job(scenes=[{'id': 'a', 's': [['ok', 'ok']]}], claims=[QUOTE, dict(QUOTE)])
        self.assertIn('duplicate claim id', out)


class Paths(unittest.TestCase):
    def paths(self, root_link, home, **env):
        r = subprocess.run([sys.executable, os.path.join(root_link, 'scripts', 'p2v_paths.py')],
                           env={**{k: v for k, v in os.environ.items() if not k.startswith('P2V_')}, 'HOME': home, **env},
                           capture_output=True, text=True)
        return dict(l.split(None, 1) for l in r.stdout.strip().splitlines())

    def test_layouts(self):
        home = tempfile.mkdtemp(prefix='p2vhome-')
        try:
            cache = os.path.join(home, '.claude', 'plugins', 'cache', 'mkt', 'doc2course', 'abc123')
            skills = os.path.join(home, '.claude', 'skills', 'doc2course')
            for d in (cache, skills):
                os.makedirs(os.path.join(d, 'scripts'))
                shutil.copy(os.path.join(ROOT, 'scripts', 'p2v_paths.py'), os.path.join(d, 'scripts'))
            p = self.paths(cache, home)
            self.assertEqual(p['P2V_TOOLS'], os.path.join(home, '.claude', 'plugins', 'data', 'doc2course-mkt'))
            self.assertEqual(p['P2V_JOBS'], os.path.join(home, 'doc2course', 'jobs'))
            p = self.paths(skills, home)
            self.assertEqual(p['P2V_TOOLS'], os.path.join(skills, '.tools'))
            self.assertEqual(p['P2V_OUT'], os.path.join(home, 'doc2course', 'videos'))
            p = self.paths(skills, home, P2V_HOME='/tmp/x y')
            self.assertEqual(p['P2V_JOBS'], '/tmp/x y/jobs')
        finally:
            shutil.rmtree(home, ignore_errors=True)


class Sources(unittest.TestCase):
    def test_kinds(self):
        tmp = tempfile.mkdtemp(prefix='p2vsrc-')
        try:
            local = os.path.join(tmp, '2610.30340.pdf')            # a local file wins over an id-looking name
            with open(local, 'wb') as f: f.write(b'%PDF-1.4')
            self.assertEqual(source_kind(local), 'local')
            self.assertEqual(source_kind('2610.30340'), 'arxiv')
            self.assertEqual(source_kind('https://arxiv.org/pdf/2610.30340'), 'arxiv')
            self.assertEqual(source_kind('https://example.edu/slides/2023.12345.pdf'), 'url')
            self.assertIsNone(source_kind(os.path.join(tmp, 'missing.pdf')))
            self.assertIsNone(source_kind('hello'))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_slug_ids(self):
        a = slug_id('8주차 실습.pdf', b'x')
        self.assertRegex(a, r'^8-[0-9a-f]{6}$')
        self.assertEqual(a, slug_id('/elsewhere/8주차 실습.pdf', b'x'))        # same file, same job
        self.assertNotEqual(a, slug_id('8주차 실습.pdf', b'y'))
        self.assertRegex(slug_id('강의.pdf', b'x'), r'^doc-[0-9a-f]{6}$')
        self.assertRegex(slug_id('Lecture 08 - Joins (v2).pdf', b'x'), r'^lecture-08-joins-v2-[0-9a-f]{6}$')


class LectureClaims(unittest.TestCase):
    def setUp(self): self.base = tempfile.mkdtemp(prefix='p2vlec-')
    def tearDown(self): shutil.rmtree(self.base, ignore_errors=True)
    PAGES = '\n=== page 1 ===\nIntro to joins\n=== page 2 ===\nAn inner join keeps matching rows only.\n'

    def run_job(self, claims, scenes=None, **kw):
        shutil.rmtree(os.path.join(self.base, 'j'), ignore_errors=True)
        make_job(self.base, 'j', self.PAGES, scenes or [{'id': 'a', 's': [['ok', 'ok']]}], claims, **kw)
        return check(self.base, 'j')

    def test_page_pinned_quote(self):
        q = {'id': 'c1', 'kind': 'quote', 'text': 'x', 'quote': 'An inner join keeps matching rows', 'used_in': ['a.0']}
        self.assertEqual(self.run_job([{**q, 'page': 2}])[0], 0)
        code, out = self.run_job([{**q, 'page': 1}])
        self.assertEqual(code, 1, out); self.assertIn('on page 1', out)

    def test_transcribed_is_review(self):
        q = {'id': 'c1', 'kind': 'quote', 'text': 'x', 'quote': 'SELECT * FROM emp', 'page': 3, 'used_in': ['a.0']}
        code, out = self.run_job([q], transcribed='\n=== page 3 ===\nSQL> SELECT * FROM emp;\n')
        self.assertEqual(code, 0, out); self.assertIn('REVIEW', out); self.assertIn('transcribed', out)

    def test_background_and_example(self):
        claims = [{'id': 'b1', 'kind': 'background', 'text': 'a key identifies a row', 'basis': 'standard definition'},
                  {'id': 'e1', 'kind': 'example', 'text': '3 rows times 2 rows = 6 rows', 'on_screen_label': 'example', 'used_in': ['a.0']}]
        code, out = self.run_job(claims, scenes=[{'id': 'a', 's': [['3 x 2 = 6 rows (example)', 'three by two is six rows']]}])
        self.assertEqual(code, 0, out); self.assertIn('FAIL 0  WARN 0', out)
        code, out = self.run_job([{'id': 'b1', 'kind': 'background', 'text': 'x'}, {'id': 'e1', 'kind': 'example', 'text': 'y'}])
        self.assertIn('WARN 2', out)


class Calc(unittest.TestCase):
    def test_checks(self):
        from calc import run_checks
        good = ['(3 + 2 - 1 + 2 + 4) / 5 == 2', 'S = [[14/5, -3/5], [-3/5, 6/5]]', 'det(S) == 3', 'matmul(S, [-3, 1]) == [-9, 3]',
                'approx(sqrt(2), 1.41)', 'sum(x*x for x in [1, 2]) == 5', '0.1 + 0.2 == 0.3', 'round(14/3, 2) == 4.67']
        self.assertEqual([r[0] for r in run_checks(good)], [True] * len(good), run_checks(good))
        bad = ['2 + 2 == 5', '__import__("os")', '9**9**9 == 1', '(1).real == 1', '3', 'y == 1', '[].append(1)', 'approx(sqrt(2), 1.5)']
        self.assertEqual([r[0] for r in run_checks(bad)], [False] * len(bad), run_checks(bad))

    def test_false_arithmetic_fails_the_video_check(self):
        base = tempfile.mkdtemp(prefix='p2vcalc-')
        try:
            c = {'id': 'e1', 'kind': 'example', 'text': '3 times 14 is 41', 'on_screen_label': 'example', 'used_in': ['a.0'], 'checks': ['3 * 14 == 41']}
            make_job(base, 'j', PAPER, [{'id': 'a', 's': [['It is 41.', 'It is 41.']]}], [c])
            code, out = check(base, 'j'); self.assertEqual(code, 1, out); self.assertIn('recomputed and wrong', out)
        finally: shutil.rmtree(base, ignore_errors=True)


class BookMarkdown(unittest.TestCase):
    def test_blocks_and_markers(self):
        from bookmd import parse, take_marks, walk
        text = ('# T\n> lead\n\n## A {#sec:a}\n**분산**은 $\\frac{1}{N}$이에요. {c:q1,q2} {p:3.1}\n\n| a | $|x|$ |\n|---|--:|\n| 1 | 2 |\n표: 캡션 {#tab:t}\n\n'
                '- one\n  more\n  - two\n- three\n\n  para\n\n:::exercise Q {#ex:q}\nwhy?\n:::answer\nbecause\n:::\n:::\n$$x=1$$ {#eq:e}\n{c:late}\n')
        bs = parse(text); kinds = [b['t'] for b in bs]
        self.assertEqual(kinds, ['h', 'quote', 'h', 'p', 'table', 'list', 'box', 'math'])
        self.assertEqual(bs[3]['marks'], {'c': ['q1', 'q2'], 'p': ['3.1'], 'def': []}); self.assertNotIn('{', bs[3]['text'].replace('\\frac{1}{N}', ''))
        self.assertEqual((bs[4]['head'], bs[4]['rows'], bs[4]['caption'], bs[4]['id']), (['a', '$|x|$'], [['1', '2']], '캡션', 'tab:t'))
        self.assertEqual(len(bs[5]['items']), 2); self.assertEqual([b['t'] for b in bs[5]['items'][0]], ['p', 'list'])
        self.assertEqual(bs[7]['marks']['c'], ['late'])
        self.assertIn(('answer'), [b['kind'] for b, _ in walk(bs) if b['t'] == 'box'])
        self.assertEqual(take_marks('`{c:x}` stays')[1]['c'], [])

    def test_errors_name_the_line(self):
        from bookmd import BookError, parse
        for text, want in [(':::key\nopen', 'line 1'), ('a\n\n:::nope\n:::', 'line 3'), ('```\nx', 'never closed'), ('| a | b |\n|---|---|\n| 1 |', 'cells'), ('$$x', 'never closed')]:
            with self.assertRaises(BookError) as e: parse(text)
            self.assertIn(want, str(e.exception))

    def test_numbers_of_formulas(self):
        from bookmd import tex_text
        self.assertEqual(nums(tex_text(r'\frac{36}{3} = 12')), ['36', '3', '12'])
        self.assertEqual(nums(tex_text(r'x_{12} + a_3^2 = 7.5')), ['7.5'])
        self.assertEqual(nums(tex_text(r'3 \times 10^{-4}')), ['3e-4'])


class Textbook(unittest.TestCase):
    """The bundled textbook job, copied and broken in one place at a time (no build needed)."""
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix='p2vbook-'); self.J = os.path.join(self.base, 'b')
        shutil.copytree(os.path.join(ROOT, 'jobs', '_smoke_book'), self.J, ignore=shutil.ignore_patterns('build'))
        self.edit('book.json', '"job": "_smoke_book"', '"job": "b"')
    def tearDown(self): shutil.rmtree(self.base, ignore_errors=True)
    def edit(self, name, a, b, sub='book'):
        p = os.path.join(self.J, sub, name); s = open(p, encoding='utf-8').read(); self.assertIn(a, s); open(p, 'w', encoding='utf-8').write(s.replace(a, b, 1))
    def run_tool(self, tool, *args):
        env = {**{k: v for k, v in os.environ.items() if not k.startswith('P2V_')}, 'P2V_JOBS': self.base}
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', tool), 'b', *args], env=env, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
    def expect(self, text, code=None):
        c, out = self.run_tool('check_book.py'); self.assertIn(text, out)
        if code is not None: self.assertEqual(c, code, out)

    def test_clean(self): self.expect('FAIL 0  WARN 0', 0)
    def test_reader_must_be_asked_first(self):
        self.edit('book.json', '"source": "unattended"', '"source": ""'); self.expect('no reader_profile', 1)
        code, out = self.run_tool('book.py'); self.assertNotEqual(code, 0); self.assertIn('ask the user first', out)
    def test_missing_point(self): self.edit('ch01.md', ' {p:2.1}', ''); self.expect('missing-coverage (source p. 2)', 1)
    def test_unsourced_number(self): self.edit('ch01.md', '약 $4.67$', '약 $4.76$'); self.expect('number 4.76', 0)
    def test_wrong_arithmetic(self): self.edit('claims/ch01.json', '36 / 3 == 12', '36 / 3 == 13'); self.expect('recomputed and wrong', 1)
    def test_term_before_definition(self): self.edit('ch01.md', '세 사람이 사탕을', '분산을 보기 전에, 세 사람이 사탕을'); self.expect('before it is defined')
    def test_longer_term_is_not_an_early_use(self):
        self.edit('terms.json', '"terms": [', '"terms": [ { "id": "anova", "term": "분산 분석", "known": true, "reason": "test" },')
        self.edit('ch01.md', '세 사람이 사탕을', '분산 분석과 달리, 세 사람이 사탕을'); self.expect('FAIL 0  WARN', 0)
        self.assertNotIn('before it is defined', self.run_tool('check_book.py')[1])
    def test_publishing_compares_contents_not_times(self):
        from verify_scope import book_changes
        self.assertIsNone(book_changes(self.J))                       # never verified
        self.assertEqual(self.run_tool('verify_scope.py', '--book')[0], 0)
        with open(os.path.join(self.J, 'VERIFY_BOOK.md'), 'w') as f: f.write('round: 1 (full)\n\noverall: PASS\n')
        self.assertEqual(book_changes(self.J), [])
        self.edit('ch01.md', '세 사람이 사탕을', '네 사람이 사탕을'); self.assertEqual(len(book_changes(self.J)), 1)
        self.edit('ch01.md', '네 사람이 사탕을', '세 사람이 사탕을'); self.assertEqual(book_changes(self.J), [])
        self.edit('claims/ch01.json', '36 / 3 == 12', '12 == 36 / 3'); self.assertEqual(len(book_changes(self.J)), 1)
    def test_short_term_inside_another_word(self):
        from check_book import term_re
        rx = term_re({'term': '우도'}); self.assertIsNone(rx.search('일반적인 경우도 보여요')); self.assertIsNotNone(rx.search('이 우도를 최대로'))
        self.assertIsNotNone(term_re({'term': '확률분포'}).search('사후확률분포'))
    def test_signpost_is_not_an_early_use(self):
        self.edit('ch01.md', '세 사람이 사탕을', '분산은 [[sec:var]]에서 설명해요. 세 사람이 사탕을'); self.assertNotIn('before it is defined', self.run_tool('check_book.py')[1])
    def test_notation_typed_as_text(self):
        self.edit('ch01.md', '![세 수와 평균의 자리예요.]', '![세 수와 평균 x_n의 자리예요.]'); self.expect('"x_n" prints as typed')
        self.edit('ch01.md', '평균 x_n의 자리예요.]', '평균 $x_n$의 자리예요.]'); self.assertNotIn('prints as typed', self.run_tool('check_book.py')[1])
    def test_draft_layout_belongs_to_the_draft(self):
        d = os.path.join(self.J, 'build', 'book'); os.makedirs(d, exist_ok=True); lay = os.path.join(d, 'layout_draft.json')
        json.dump({'pages': 3, 'problems': [['WARN', 'page 2', 'draft problem']], 'chapters': ['ch01']}, open(lay, 'w'))
        self.assertIn('draft problem', self.run_tool('check_book.py', '--chapters', 'ch01')[1]); self.assertNotIn('draft problem', self.run_tool('check_book.py')[1])
        json.dump({'pages': 3, 'problems': [], 'chapters': ['ch02']}, open(lay, 'w')); self.assertIn('not built yet', self.run_tool('check_book.py', '--chapters', 'ch01')[1])
    def test_exercise_needs_solution(self): self.edit('ch01.md', ':::answer', ':::note'); self.expect('exercise without an :::answer', 1)
    def test_deck_stays_invisible(self): self.edit('ch01.md', '제곱을 더하면', '슬라이드처럼 제곱을 더하면'); self.expect('material the reader never sees')
    def test_source_lecture_stays_invisible(self):
        self.edit('ch01.md', '제곱을 더하면', '원본 이미지와 달리 제곱을 더하면'); self.assertNotIn('never sees', self.run_tool('check_book.py')[1])
        self.edit('ch01.md', '원본 이미지와 달리', '원본은 다르게 적었지만'); self.expect('material the reader never sees')
    def test_dangling_reference(self): self.edit('ch01.md', '{c:e_q}', '{c:nope}'); self.expect('no such claim', 1)
    def test_lecture_links(self):
        self.edit('script.json', '"sec": "sec:var"', '"sec": "sec:gone"', sub=''); self.expect('no section "sec:gone"', 1)
        self.edit('script.json', '"sec": "sec:gone"', '"sec": ""', sub=''); self.expect('no lecture scene teaches section 1.2')
        self.edit('book.json', '"title": "" }', '"title": "", "map": {"ch1": "sec:mean", "ch2b": "sec:var"} }'); self.expect('FAIL 0  WARN 0', 0)
        self.edit('book.json', '"ch2b": "sec:var"', '"ch2": ["sec:mean", "sec:var"], "ch2b": "sec:var"'); self.expect('FAIL 0  WARN 0', 0)
        from bookmd import lecture_links, load
        got = {k: [r['scenes'] for r in v] for k, v in lecture_links(load(self.J), self.base)['by_section'].items()}
        self.assertEqual(got, {'sec:mean': [['ch1', 'ch2']], 'sec:var': [['ch2', 'ch2b']]})
    def test_html(self):
        from bookmd import Html, lecture_links, load
        os.makedirs(os.path.join(self.J, 'build')); json.dump([{'id': i, 'start': k * 60, 'dur': 60, 'sents': []} for k, i in enumerate(('ch1', 'ch2', 'ch2b'))], open(os.path.join(self.J, 'build', 'timing.json'), 'w'))
        self.edit('book.json', '"title": "" }', '"title": "1부", "url": "https://youtu.be/x" }'); self.edit('ch01.md', '![세 수와 평균의 자리예요.](figures/mean.svg){#fig:mean}', '')
        b = load(self.J); h = Html(b, lecture_links(b, self.base)); doc = h.document('')
        self.assertIn('강의 1부 1:00–3:00', doc); self.assertIn('https://youtu.be/x?t=60', doc)
        self.assertEqual(len(h.errors), 1, h.errors)                  # the reference to the removed figure
        self.assertNotIn('{c:', doc); self.assertNotIn('{p:', doc); self.assertIn('표 1-1', doc)
        self.assertGreater(doc.index('분산도 0이에요'), doc.index('id="answers"'))   # solutions only at the end
    def test_draft_of_one_chapter_knows_the_others(self):
        from bookmd import Html, load
        self.edit('book.json', '"chapters": [', '"chapters": [ { "id": "ch00", "title": "앞 장", "points": [] },')
        open(os.path.join(self.J, 'book', 'ch00.md'), 'w', encoding='utf-8').write('# 앞 장\n> 한 줄\n\n## 앞 절 {#sec:before}\n첫 문장이에요.\n')
        self.edit('ch01.md', '제곱을 더하면', '[[sec:before]]처럼 제곱을 더하면'); b = load(self.J, ['ch01']); h = Html(b); doc = h.document('')
        self.assertEqual([e for e in h.errors if 'points to nothing' in e], []); self.assertNotIn('첫 문장이에요', doc)      # numbered, but not printed
        open(os.path.join(self.J, 'book', 'ch00.md'), 'w', encoding='utf-8').write('## 아직 쓰는 중\n:::key\n'); load(self.J, ['ch01'])
    def test_lecture_reuses_book_claims(self):
        code, out = check(self.base, 'b'); self.assertEqual(code, 0, out); self.assertIn('FAIL 0  WARN 0', out)
        self.edit('claims.json', '"id": "e_var"', '"id": "e_other"', sub=''); code, out = check(self.base, 'b')
        self.assertEqual(code, 1); self.assertIn('no claim with this id', out); self.assertIn('num 4.67', out)
    def test_recheck_lists_changed_sections(self):
        env = {**os.environ, 'P2V_JOBS': self.base}
        run = lambda: json.loads(subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'verify_scope.py'), 'b', '--book'], capture_output=True, text=True, env=env).stdout)
        self.assertEqual((run()['mode'], run()['out']), ('full', 'VERIFY_BOOK.md'))
        open(os.path.join(self.J, 'VERIFY_BOOK.md'), 'w').write('| section | layer | verdict | note |\n|---|---|---|---|\n| sec:var | T4 | too-hard | x |\n\noverall: FIX-AND-RERUN\n')
        self.edit('ch01.md', '제곱을 더하면 14이고', '세 제곱을 더하면 14이고'); d = run(); self.assertEqual((d['mode'], d['changed_scenes']), ('recheck', ['sec:var'])); first = d['round']
        rep = os.path.join(self.J, 'VERIFY_BOOK.md'); old = open(rep).read(); open(rep, 'w').write('round: 1 (full)\n' + old)
        self.edit('ch01.md', '값을 모두 더해서', '값을 전부 더해서'); d = run()             # brief asked again before the verifier ran: same round, nothing lost
        self.assertEqual((d['round'], d['changed_scenes']), (first, ['sec:mean', 'sec:var']))
        delta = open(os.path.join(self.J, d['delta']), encoding='utf-8').read(); self.assertIn('too-hard', delta); self.assertIn('세 제곱을 더하면', delta)


class TopicJobs(Textbook):
    """The same textbook as a topic job: points and claims must name pages of the joined sources."""
    SOURCES = [{'id': 's1', 'origin': 'https://a.edu/notes.pdf', 'url': 'https://a.edu/notes.pdf', 'kind': 'url', 'title': 'Notes <A>', 'license': 'CC BY 4.0', 'orig_pages': [7], 'pages': [1, 1]},
               {'id': 's2', 'origin': 'https://b.org/mean', 'url': 'https://b.org/mean', 'kind': 'web', 'title': 'Page B', 'license': 'unknown', 'accessed': '2026-01-02', 'orig_pages': [1], 'pages': [2, 2]}]
    def setUp(self):
        super().setUp(); self.write_meta(self.SOURCES)
        B = os.path.join(self.J, 'book'); inv = json.load(open(os.path.join(B, 'inventory.json'), encoding='utf-8'))
        self.points = [{**q, 'pages': [1, 2]} for pg in inv['pages'] for q in pg.get('points', [])]; self.write_inv()
        for f in os.listdir(os.path.join(B, 'claims')):
            p = os.path.join(B, 'claims', f); d = json.load(open(p, encoding='utf-8'))
            for c in d['claims']:
                if c['kind'] == 'background': c['pages'] = [1]
            json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    def write_meta(self, sources): json.dump({'source': 'topic', 'doc_type': 'topic', 'pages': 2, 'sources': sources}, open(os.path.join(self.J, 'paper', 'meta.json'), 'w'))
    def write_inv(self): json.dump({'topics': [{'id': '1', 'title': 't', 'points': self.points}]}, open(os.path.join(self.J, 'book', 'inventory.json'), 'w'), ensure_ascii=False)
    def test_missing_point(self): self.edit('ch01.md', ' {p:2.1}', ''); self.expect('missing-coverage (source p. 1, 2)', 1)
    def test_wrong_arithmetic(self): self.edit('claims/ch01.json', '36 / 3 == 12', '36 / 3 == 13'); self.expect('recomputed and wrong', 1)
    def test_point_needs_sources(self):
        q = self.points[0]; q['pages'] = []; self.write_inv(); self.expect('no source: give "pages"', 1)
        q['pages'] = [9]; self.write_inv(); self.expect('no such source page: [9]', 1)
        q['pages'] = [1]; self.write_inv(); self.expect('only one source says this', 0)
        q['one_source'] = 'the original paper'; self.write_inv(); self.expect('FAIL 0  WARN 0', 0)
    def test_two_entries_of_one_document_are_one_source(self):
        self.write_meta([self.SOURCES[0], {**self.SOURCES[1], 'origin': self.SOURCES[0]['origin']}]); self.expect('only one source says this')
    def test_unused_source(self):
        self.write_meta([*self.SOURCES, {**self.SOURCES[1], 'id': 's3', 'origin': 'https://c.org', 'title': 'Page C', 'pages': [3, 3]}])
        self.expect('source "Page C" is never cited'); self.assertNotIn('"Page B" is never', self.run_tool('check_book.py')[1])
    def test_claims_need_pages(self):
        from check_claims import check_sources
        run = lambda c: [(r[0], r[2]) for r in check_sources(self.J, [{'id': 'x', 'text': 't', **c}])]
        bg = {'kind': 'background', 'basis': 'b'}
        self.assertIn('background without a source', str(run(bg))); self.assertEqual([r[0] for r in run({**bg, 'pages': [2]})], ['REVIEW'])
        self.assertEqual([r[0] for r in run({**bg, 'unsourced': 'school algebra'})], ['REVIEW'])
        for bad in ([3], '2', ['2']): self.assertIn('FAIL', [r[0] for r in run({**bg, 'pages': bad})], bad)
        self.assertIn('quote without "page"', str(run({'kind': 'quote', 'quote': 'something long enough'})))
    def test_source_list_in_the_book(self):
        from bookmd import Html, load
        doc = Html(load(self.J)).document(''); at = doc.index('<h1 id="sources">')
        for x in ('Notes &lt;A&gt;', 'PDF 7쪽', 'CC BY 4.0', 'https://b.org/mean', '2026-01-02 확인'): self.assertIn(x, doc[at:])
        self.assertNotIn('unknown', doc[at:])
    def test_particle_after_reference(self):
        import re
        from bookmd import JOSA, josa
        for label, typed, want in (('식 (2.2)', '을', '를'), ('표 4-3', '로', '으로'), ('식 (2.8)', '은', '은'), ('그림 1-7', '으로', '로'), ('식 (2.17)', '가', '이'), ('예제 3-10', '와', '과'), ('5장', '로', '으로'), ('표 4-2', '이에요', '예요'), ('Figure 2', '', '')):
            self.assertEqual(josa(label, typed), want, label)
        for text, hit in (('은 ', '은'), ('으로는', '으로'), ('이어진', None), ('은행', None), ('의 ', None), ('과의', '과')):
            m = re.match(JOSA, text); self.assertEqual(m.group(0) if m else None, hit, text)
    def test_split_chapter(self):
        from book import part_name
        from bookmd import Html, load
        self.points[0]['pages'] = [1]; [q.update(pages=[1]) for q in self.points]; self.write_inv()      # page 2 (Page B) is not behind this chapter
        p = os.path.join(self.J, 'book', 'terms.json'); d = json.load(open(p, encoding='utf-8')); d['terms'].append({'id': 'elsewhere', 'term': '딴 장의 말', 'def': '다른 장에서 배워요.'}); json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
        book = load(self.J, ['ch01']); [c.pop('page', None) for c in book['claims']['claims']]; whole = Html(book).document(''); book['part'] = True; doc = Html(book).document('')
        self.assertIn('딴 장의 말', whole); self.assertNotIn('딴 장의 말', doc); self.assertIn('Notes &lt;A&gt;', doc); self.assertNotIn('b.org', doc)
        c = book['chapters'][0]; self.assertIn(c['title'], doc[:doc.index('id="toc"')]); self.assertEqual(part_name(book), f'{book["meta"]["title"]} 1강 - {c["title"]}')

class Topics(unittest.TestCase):
    def test_pages(self):
        from topic import parse_pages, source_of
        self.assertEqual(parse_pages('3-5, 9,4', 9), [3, 4, 5, 9])
        for bad in ('0', '5-3', '10', 'x', '', '1,'): self.assertRaises(ValueError, parse_pages, bad, 9)
        m = {'sources': TopicJobs.SOURCES}; self.assertEqual((source_of(m, 1)[1], source_of(m, 2)[0]['id'], source_of(m, 3)), (7, 's2', (None, None)))
    def test_create(self):
        base = tempfile.mkdtemp(prefix='p2vtopic-')
        try:
            run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'topic.py'), *a], capture_output=True, text=True, env={**os.environ, 'P2V_JOBS': base})
            r = run('topic', '칼만 필터'); self.assertEqual(r.returncode, 0, r.stderr); self.assertRegex(r.stdout, r'^job: doc-[0-9a-f]{6}\n')
            self.assertNotEqual(run('topic', '칼만 필터').returncode, 0)                 # never overwrites a job
            self.assertEqual(run('topic', 'Kalman', '--job', 'kalman').returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(base, 'kalman', 'BRIEF.md'))); self.assertIn('no sources yet', run('source', 'kalman', '--list').stdout)
            self.assertNotEqual(run('source', 'kalman', 'missing.pdf').returncode, 0); self.assertNotEqual(run('topic', 'x', '--job', '../x').returncode, 0)
        finally: shutil.rmtree(base, ignore_errors=True)


class BookFigures(unittest.TestCase):
    def test_svg(self):
        from bookfig import Fig, _subs
        self.assertEqual(re.sub(r'<[^>]+>', '', _subs('V_M, s_d + x_train', 14)), 'VM, sd + x_train')       # one-letter names get a real subscript
        f = Fig(300, 120); f.box(10, 10, 90, 40, '데이터'); f.arrow(110, 30, 180, 30, 'a < b'); ax = f.axes(190, 10, 100, 90, (-1, 1), (0, 1), xticks=[-1, 0, 1]); ax.curve(lambda x: x * x)
        import xml.dom.minidom
        s = f.svg(); xml.dom.minidom.parseString(s); self.assertIn('a &lt; b', s); self.assertIn('\u22121', s)
        with self.assertRaises(ValueError): Fig().box(0, 0, 40, 30, '너무 긴 글자가 들어간 상자')


class SceneBriefHelpers(unittest.TestCase):
    def test_reexports_listed(self):
        from scene_brief import helper_exports
        src = "export { A, head as h } from '/engine/kit.js';\nexport { tag };\nexport * from './x.js';\nexport const foo = 1;\n"
        self.assertEqual(helper_exports(src), ['foo', 'A', 'h', 'tag', '* from ./x.js'])

class VerifyRounds(unittest.TestCase):
    """scripts/verify_scope.py: round 1 full, later rounds list only open findings and changed scenes."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.J = os.path.join(self.tmp, 'vj'); os.makedirs(self.J)
        self.env = {**os.environ, 'P2V_JOBS': self.tmp}
        self.write('script.json', {'lang': 'ko', 'scenes': [{'id': 'a', 's': [['가', '가']]}, {'id': 'b', 's': [['나', '나']]},
                                                           {'id': 'c', 's': [['다', '다']]}]})
        self.write('claims.json', {'claims': [{'id': 'k1', 'kind': 'background', 'text': 'x', 'used_in': ['b.0']}]})
        open(os.path.join(self.J, 'common.js'), 'w').write("import { C } from '/engine/core.js';\nexport function helper() { return 1; }\n")
        open(os.path.join(self.J, 'scenes.js'), 'w').write(
            "import { helper } from './common.js';\nexport const a = () => ({ draw() {} });\n"
            "export const b = () => ({ draw() {} });\nexport const c = () => ({ draw() { helper(); } });\n")
    def tearDown(self): shutil.rmtree(self.tmp)
    def write(self, name, obj): json.dump(obj, open(os.path.join(self.J, name), 'w'), ensure_ascii=False)
    def run_scope(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'verify_scope.py'), 'vj'], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr); return json.loads(r.stdout)
    def report(self, rows):
        open(os.path.join(self.J, 'VERIFY.md'), 'w').write('| claim | layer | verdict | note | fix |\n|---|---|---|---|---|\n' + rows + '\noverall: FIX-AND-RERUN\n')

    def test_rounds(self):
        d = self.run_scope(); self.assertEqual((d['round'], d['mode']), (1, 'full'))
        self.assertEqual(self.run_scope()['mode'], 'full')            # no finished report yet: still a full check
        self.report('| k1 | 2 | ok | fine | - |\n| a.0 | 4 | wrong | overflow | shrink |\n')
        d = self.run_scope(); self.assertEqual((d['mode'], d['changed_scenes']), ('recheck', []))
        delta = open(os.path.join(self.J, d['delta'])).read()
        self.assertIn('| a.0 | 4 | wrong', delta); self.assertNotIn('| k1 | 2 | ok', delta)
        c = json.load(open(os.path.join(self.J, 'claims.json'))); c['claims'][0]['text'] = 'y'; self.write('claims.json', c)
        self.assertEqual(self.run_scope()['changed_scenes'], ['b'])   # scene that uses the changed claim
        src = open(os.path.join(self.J, 'common.js')).read().replace('return 1', 'return 2')
        open(os.path.join(self.J, 'common.js'), 'w').write(src)
        self.assertEqual(self.run_scope()['changed_scenes'], ['c'])   # scene that calls the changed helper
        src = open(os.path.join(self.J, 'scenes.js')).read().replace("export const a = () => ({ draw() {} });", "export const a = () => ({ draw() { 1; } });")
        open(os.path.join(self.J, 'scenes.js'), 'w').write(src)
        self.assertEqual(self.run_scope()['changed_scenes'], ['a'])   # only the edited factory, not the whole file


class Cli(unittest.TestCase):
    def p2v(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('P2V_')}
        r = subprocess.run([P2V, *args], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_rejects_bad_job_ids(self):
        for bad in ('../scripts', 'a b', '.hidden', ''):
            code, out = self.p2v('check', bad)
            self.assertEqual(code, 2, (bad, out))

    def test_missing_job(self):
        code, out = self.p2v('check', 'no-such-job-xyz')
        self.assertIn(code, (2, 3), out)

    def test_unknown_command(self):
        self.assertEqual(self.p2v('bogus')[0], 2)


if __name__ == '__main__':
    unittest.main(verbosity=1)
