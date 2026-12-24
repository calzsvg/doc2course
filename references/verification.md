# Verification (replaces script approval)

The writer and the verifier must be different contexts. The agent that wrote the script does not
grade it. Use a fresh subagent (Claude Code: Task/Agent tool) or a separate agent process (`p2v verify <id>`, a fresh `claude -p` process). It sees
only: `paper/paper.txt`, `paper/transcribed.txt` (if any), `paper/meta.json`, `paper/pages/*.jpg`, `script.json`,
`claims.json`, `BRIEF.md`, the scene files, `build/VERIFY_auto.md`, `build/preview_*.jpg`, `build/onscreen.json`, and
this file. It runs after the scenes exist and the preview is made (SKILL.md step 9).

Long videos: split by chapter (`p2v verify <id> --scenes a,b,c` writes `VERIFY_<first scene>.md`, or one subagent per
chapter). Each part checks its own claims and screens plus Layer 3 for its chapter; then one merged `VERIFY.md` adds the
whole-video flow check (chapter order, nothing important skipped) and takes the worst part verdict as overall.

## Layer 1. Numbers and sentences (mechanical, `p2v check <id>` = `scripts/check_claims.py`)
Required: **FAIL 0, WARN 0**.

Numbers it looks at: subtitles, narration text, string literals in the job's `.js` files, and `build/onscreen.json`,
the list of every string the player actually drew (written by `p2v preview` and `p2v render`). The last source is
what catches numbers that templates draw from JS values (bar values, axis ticks, `${v.toFixed(1)}s`).
Narration numbers are read both as digits and as English number words ("sixty point nine" = 60.9).
A number counts as covered only through a claim that itself passed, or through `allow_numbers` with a reason
(axis gridlines, animated parameter values, ids, product names like H100 read aloud). A subtitle or narration
number above 10 must also come from a claim whose `used_in` lists that sentence, so a count of 42 objects cannot
vouch for "42% higher". `table` claims are searched only inside the cited table (between the neighbouring captions). Illustrative numbers that are not from the paper must not
appear on screen unless they are labeled as illustrative there.

claims.json kinds:
| kind | required fields | passes when |
|---|---|---|
| `quote` | `quote` (verbatim from paper.txt, prose only, avoid math glyphs) | substring match after whitespace/hyphenation normalization |
| `table` | `table` ("Table 9"), `row` (row label as printed), `values` (exact printed strings) | caption exists and one text line holds the row label and all values |
| `derived` | `from` (claim ids), `derivation` (show the arithmetic), `on_screen_label` | always REVIEW: verifier recomputes |
| `opinion` | `on_screen_label` | always REVIEW: verifier judges framing |
| `background` | `basis` (why this is standard knowledge) | always REVIEW: verifier confirms it is correct, standard, and does not contradict the document |
| `example` | `on_screen_label` | always REVIEW: verifier recomputes the worked example and checks it is labeled on screen |
| `book` | nothing else (same `id` as a claim of the textbook) | the textbook claim passes; its numbers and `checks` count for the lecture too |

Any claim may add `checks`: lines of arithmetic that the check recomputes (`scripts/calc.py`); a false one is a FAIL.

`quote` claims may add `page: N` (the quote must be on that page; recommended for slides). A quote or table row found only
in `paper/transcribed.txt` (pages without a text layer) is REVIEW: the verifier opens `paper/pages/p-NNN.jpg` and
confirms the transcription matches the image exactly.

Coverage: every number in subtitles and on-screen string literals must appear in some claim's
`values`/`quote`/`text`/`row`/`table`/`derivation`, or in `allow_numbers` with a reason.
Rounded display values go in the claim `text` next to the exact value ("31.26 (≈31)").

Topic jobs (`meta.json` `source: "topic"`, several sources): a `background` claim names the source `pages` that say it, or `unsourced` with a reason; a
`quote` always has `page`. Open those pages: a claim its page does not support is `wrong`.

## Layer 2. Conditions and context (verifier)
For each result claim, check the conditions the paper attaches, and that the video keeps them:
- benchmark, split, metric direction (higher/lower is better), units
- comparison set ("among compared methods") and who the baseline is
- training condition (fine-tuned per benchmark? ablation subset? number of cameras?)
- hardware and input size for speed/memory numbers
- whether a number is the paper's headline or a cherry-picked row
Verdict per claim: `ok` / `missing-qualifier` / `misleading` / `wrong`.

## Layer 0. Transcription (verifier, only when `paper/transcribed.txt` exists)
- Every transcribed page matches its page image; nothing added, nothing paraphrased. Wrong transcription → `wrong`.

## Layer 3. Flow (verifier)
- Papers: script order follows the paper's logic: problem → method → results → limits.
- Topic jobs: script order follows the syllabus (or the textbook); every syllabus point is taught, none beyond the sources.
- Slides/handouts: script order follows the deck; every content slide is covered or listed as skipped in BRIEF.md with a
  reason; chapters match the deck's sections; worked examples are correct; check-question answers follow from what the
  video taught; background additions are marked as such and do not contradict the lecture.
- Coverage (slides/handouts): for every content slide in range, read the slide (page image for figures) and check
  each point against BRIEF.md's point-coverage table and the narration. A point that is missing, only shown on
  screen, or only "mentioned" without being explained is `missing-coverage`; the verdict is FIX-AND-RERUN, not an
  optional note. A point dropped to meet a time target is never an acceptable skip reason.
- Depth: the video explains more than the slide (reasons, intermediate steps, examples); a scene that only restates
  its slide is a finding.
- Slides/handouts: the deck stays invisible (`references/long-form.md`). Any reference to the slides or handout in
  subtitles, TTS or on-screen text, any deck error pointed out to the viewer, or a scene that repeats a deck error as
  fact is a finding (FIX-AND-RERUN), unless the user asked for a follow-along video. Check the errors listed in
  BRIEF.md section 8 against what the video teaches. License credits are not findings.
- Long videos: no padding (repeated points, filler sentences); each chapter teaches something new.
- The paper's own contributions are not confused with prior work it cites (e.g. VGGT, PETR, Instant NuRec).
- The headline claims in the abstract are represented; nothing important is contradicted later in the paper.
- Limitations section is reflected. If a design choice hurt a metric (an ablation got worse), the video does not hide it.
- No claim the document does not make ("real-time", "state of the art" without qualifier, "first ever", "always").

## Layer 4. Screen (verifier, with `build/preview_*.jpg` or `contact.jpg`)
- On-screen numbers = subtitles = claims (same rounding everywhere).
- Approximations and opinions carry the `on_screen_label` shown in claims.json.
- Text does not overflow panels, collide, or sit under subtitles; nothing important is off-frame.
- Every mechanism scene has a location cue first.

## Layer 5. Licensing (verifier)
- `meta.json.license` and `figure_reuse` recorded in BRIEF.md.
- No document figures or page images (`pageImage`) unless allowed; if used, credited on screen
  ("adapted from ..., CC BY 4.0, changes made"; for the user's own slides, the source they asked for).
- No dataset imagery (Waymo, nuScenes, etc.) inside the video unless its terms allow it.
- Voice and music licenses recorded. No logos.

## Output: `jobs/<id>/VERIFY.md`
```
# Verification: <id>
verifier: <model/agent>, date
layer1: FAIL 0 WARN 0 (attach VERIFY_auto summary)
| claim | layer | verdict | note | fix |
...
overall: PASS | FIX-AND-RERUN | BLOCKED (needs user)
```
Loop: fix → re-run layer 1 → re-verify changed claims. Stop after 3 loops and report BLOCKED with
the open items. Only a PASS goes to the final render.

## Re-check rounds (round 2 and later)
Round 1 checks everything. A re-check does not start over: `p2v verify <id>` (or `p2v verify <id> --brief` for a verifier
subagent) works out what changed since the last round (`scripts/verify_scope.py`), archives the previous report to
`build/verify_rounds/`, and writes `build/verify_delta.md` with:
- the previous round's findings that were not `ok`
- the scenes that changed (script entry, a claim they use, their own scene code, or a helper/import they depend on),
  with their sentences and claims
- the preview sheets that show those scenes (`build/preview_index.json`, written by `p2v preview`)

The verifier re-checks every open finding and every changed scene with all layers that apply, reads source passages
with grep and opens only the cited page images and the listed preview sheets, and edits the previous report in place
(fixed rows become `ok (fixed in round N)`; unchanged rows stay). `--full` forces a full round (use it when the
outline, chapter order or many scenes changed, since Layer 3 flow is only checked in full). The rounds are counted
per job: after round 4 (one full check and three re-checks) `p2v verify` warns, and the run stops with BLOCKED.

## Textbook (`p2v verify <id> --book` → `VERIFY_BOOK.md`)
Same separation: the verifier did not write the book. It runs **after** the test reader (`textbook.md`, "Test reader") and reads that report
(`READER*.md`). Layers, on top of Layer 0 (transcription) and Layer 2 (conditions) above:
- **T1 Mechanical.** `p2v check <id> --book` = `scripts/check_book.py`: FAIL 0, WARN 0. It recomputes the `checks` of the claims, so
  look at whether the checks really test what the text says, and work out by hand every example, exercise and solution that has none.
- **T2 Correctness.** Every definition, derivation step, example, solution and figure is right, with its conditions. Go through derivations
  line by line. A figure must show what the caption and the text say (positions, directions, slopes, order).
- **T3 Coverage.** Read each source page (page image for figures) and compare it with `inventory.json`: a point the page teaches that is not
  listed is `missing-coverage`. For each listed point, the marked block must *explain* it, not mention it. Judge every `skip` reason.
  Topic jobs: compare with the syllabus instead. Every point of `inventory.json` `topics` must be supported by *each* of its `pages` (open them; `meta.json`
  `sources` tells whose page it is); `one_source` and `unsourced` reasons must hold, and sources counted as two must be independent. Unsupported → `wrong`. Sources that
  disagree without the book saying so → `misleading`. Something the syllabus needs but does not list → `missing-coverage`. Source pages nobody uses are no finding.
- **T4 Level.** `reader_profile` and `level_sample` describe the reader. A step, symbol or word they cannot know and are not taught is
  `too-hard`; pages that teach what they said they know are `too-easy`; a chapter whose tone leaves the sample is a finding. Points in `READER*.md` that
  are still open are findings. When `source` is `unattended`, judge against the profile as written.
- **T5 Teaching.** Each section answers a question, says why, and has the example its idea needs. Order: nothing depends on something later.
- **T6 Lecture link** (when `lectures` is set). The linked scenes teach that section, and no scene that teaches a section is left unlinked (a section may be
  taught in several places; scenes about things the book leaves out stay unlinked). Terms and example numbers are the same on both sides. The same symbol
  never means two things; where the book writes something differently from an existing video, it says so at that place. The printed times are computed from
  `build/timing.json`: spot-check one.
- **T7 Pages.** Overview in `build/book/sheet_*.jpg`, details in `build/book/pages/`: headings at the bottom of a page, split examples, crowded or unreadable figures, formulas or
  tables that run out, wrong numbering, table of contents, solutions and glossary present.
- **T8 Deck invisible, licensing.** No reference to slides or handouts, no copied passages or figures. License and figure reuse are in `paper/meta.json`;
  the cover's `credit` names the source when it is a paper or its license asks for it. (BRIEF.md, voice and music belong to the video.)

Report: first line `round: 1 (full)`, then one row per finding, and one `ok` row per section, example and exercise with your own result:
`| where (section or claim id; several with commas) | layer | verdict | must / minor | note | fix |`
Verdicts: `ok`, `wrong`, `missing-qualifier`, `misleading`, `missing-coverage`, `no-reason` (stated without the why), `order`, `too-hard`, `too-easy`,
`lecture-mismatch`, `deck-visible`, `layout`. `must`: a reader learns something false, cannot follow, misses a point, or meets a broken page. `minor`: everything else.
Last line `overall: PASS` (no open `must`; list the `minor` ones), `FIX-AND-RERUN` or `BLOCKED`.
