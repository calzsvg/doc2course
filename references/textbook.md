# The textbook

`p2v book` turns a job into a printed-style textbook (A4 PDF) written for one reader: the person who asked for it.
It explains the same source as the lecture video, goes deeper than the lecture, and is **linked** to it section by section.

```
<jobs>/<id>/book/
  book.json        title, reader, reader_profile, level_sample, chapters, lectures
  inventory.json   every source page and every point it teaches (coverage is checked against this)
  terms.json       every technical term: definition for the glossary, aliases, or "known"
  ch01.md ...      the text (Markdown dialect below)
  claims/ch01.json the facts, examples and background behind the text
  figures.py       draws figures/*.svg (scripts/bookfig.py); figures_ch02.py for one chapter, when chapters are written side by side
```

## Ask first (before any outline or text)
A textbook at the wrong level is useless, so the reader's background is settled **before** anything is written.
`p2v book`, `p2v write` and the check refuse to work until `reader_profile` is filled in.

1. Fetch the source and read just enough to know its central ideas and what it takes for granted.
2. Pick **one concept from this source** that is central and typical of its difficulty. Write the same explanation of
   it at three levels, 3-5 sentences each, with the real symbols and a real small number from the topic. The samples must be
   correct and must differ in what they assume, not in length. Show them in the chat, under the level names.
3. Ask in one dialog (AskUserQuestion), in the user's language. The dialog may hide the chat, so each level option's
   description repeats the heart of its sample in one or two sentences.
   - **Level** (single choice): the three levels, each with its sample. "Other" is the reader's own words → `custom`.
   - **What they already know** (multiple choice): the 3-4 prerequisites this source relies on most, each phrased so it
     can be answered honestly ("I can multiply matrices by hand", not "linear algebra"). None of them is a valid answer: say in the
     question how to give it ("if none, write 'none' under Other"), because the dialog may not accept an empty choice. If they tick a later
     topic but not one it rests on (eigenvalues, but not matrix products), believe both answers: teach the missing one, briefly.
   - **What to make**, only if the request did not say: textbook and lecture, linked (recommended) / textbook only /
     lecture only.
4. Record the answers in `book.json`:
   `"reader_profile": {"source": "asked", "level": "standard", "knows": ["matrix multiplication"], "new": ["eigenvalues"], "goal": ""}`,
   the chosen sample in `level_sample` (the voice every chapter copies), and one line for the cover in `reader`.
   What the user did not tick goes in `new` and is **taught** in the book, not assumed. A lecture without a textbook
   records the same answers in BRIEF.md section 2.

The level given in the request ("for beginners", "대학원 수준") answers the first question; still ask what they know
(`"source": "override"` if they said that too). In an unattended run (the input says `unattended`; `p2v run` adds it) ask nothing: use the
level of the input or `standard`, with everything the source relies on in `new`, `"source": "unattended"`, and say so in the report.

## Language
Textbooks are written in **Korean** (해요체, `"lang": "ko"`), also when the source is an English paper; another language only when the user asks for it.
From an English source: write it as Korean prose, not as a translation; the established Korean term first, the English original once in
parentheses; names of models, datasets and methods stay as they are; quotes in `claims/` stay verbatim in the source's language. A linked
lecture uses the language of its book.

## Levels
| | `beginner` | `standard` | `advanced` |
|---|---|---|---|
| Reader | no background in the field; school mathematics | takes this course: has its prerequisites, new to this topic | works in the field; wants the full argument |
| New idea starts with | an everyday situation, then a picture, then the name | a small concrete problem, then the definition | the precise statement, then what it buys |
| Formulas | one at a time, read aloud in words, numbers put in before symbols | every symbol explained where it appears; every step of a derivation shown | complete derivations with conditions; routine algebra may be named instead of shown |
| Prerequisites | taught from zero where first needed (`:::start`, or a chapter 0) | one-paragraph reminder in `:::start` | listed, not taught |
| Boxes | analogy in every chapter; many small examples | example per idea; analogy where it helps | assumptions, edge cases, links to the literature in the source |
| Exercises | same steps as an example, new numbers | one computation, one "why" | proofs, limits, "what breaks if" |

Never lower the content with the level: a beginner's book covers the same points and is therefore *longer*. An analogy
says where it stops being true. Do not talk down ("easy", "simply", "당연히").

## Order of work
1. **Ask first** (above).
2. **Inventory.** (A topic job lists syllabus points with their source pages instead: `topic.md`, step 6.) `inventory.json`: every source page once, `{"page": 5, "kind": "content", "points": [{"id": "5.1", "text": "..."}]}`;
   other kinds: `title`, `agenda`, `admin`, `references`. A point is anything a reader should be able to explain afterwards: each bullet, formula, labelled part of
   a figure, step of an example. Leaving one out needs `"skip": "reason"`; "too long" is not a reason. Source errors: write
   the correct version in the point and note the error in `"source_error"`; the book teaches the correct version only.
3. **Chapters.** Order by what depends on what, which may differ from the source order. 3-7 sections per chapter; one running
   example through the whole book if the topic allows it. Put each chapter's point ids in `book.json` (`"points": [...]`).
   `"pages": [first, last]` limits the book to part of the source.
   Chapters are written in separate contexts, so what they share is settled here, in `book.json`, before the first one:
   `"notation": {"$\\sigma_d$": "singular value; the standard deviation of axis d is $s_d$"}` (every symbol of the book, one meaning each, clashes in the source
   resolved), `"running_example"` (its data and every number derived from it, computed with `p2v calc`), and one `"plan"` per chapter: its question, its
   sections, which prerequisite from `new` it teaches, what it leaves to a later chapter.
4. **Terms.** List every technical term. New ones get `def` (one or two sentences, in the reader's words); the reader's
   own vocabulary gets `"known": true`.
5. **Write**, one chapter per fresh context: `p2v write <id> --chapter ch02 --brief` gives the prompt for a subagent
   (chapters in order, because later ones use earlier terms and symbols). Build and check each chapter before the next.
   Chapters that do not build on each other may be written side by side: `p2v book <id> --split --chapters ch02` builds one in `build/book/parts/ch02/` without touching the rest.
6. **Build and look**: `p2v book <id>`, open every `build/book/sheet_*.jpg` (details: `build/book/pages/`), then `p2v check <id> --book`: FAIL 0, WARN 0.
7. **Test reader, then verifier**, two fresh contexts: `p2v verify <id> --book --reader --brief`; fix where the reader got lost; then
   `p2v verify <id> --book --brief`, and loop until PASS (3 rounds at most). A large rewrite after the first reader deserves a second one.
8. **Lecture** from the finished book, see below. Then `p2v book <id> --publish`; `--split` publishes one PDF per chapter instead (own cover, contents, solutions, glossary, sources).

## Linked with the lecture
The textbook is the base and the lecture is made from it, so both use the same order, symbols, terms and examples.
- Every teaching scene of `script.json` belongs to a section: `"sec": "sec:var"` on the first scene of that section (it
  holds until the next `sec`; `"sec": ""` ends it, for a recap; a list names several sections). Lecture parts that are separate jobs (`<id>-p1`) name the
  book with `"book": "<id>"`.
- Facts and examples are taken over, not rewritten: `{"id": "e_cov", "kind": "book", "used_in": ["cov.0"]}` in the lecture's
  `claims.json` reuses the textbook claim, with its numbers and its recomputed `checks`.
- `book.json` lists the lectures: `"lectures": [{"job": "<id>-p1", "title": "1부", "url": ""}]`. `url` (once the user has
  published the video) turns the times into links. A video that already exists is linked without touching it:
  `"map": {"<scene id>": "<section id>", ...}` (`""` ends a section). The book then takes over the video's symbols and words, or says where it differs.
- Then each side shows the other by itself: the video shows the section number beside its chapter title ("교재 1.2"),
  the book shows the lecture time under each section title and in a table at the end.
- A section without a lecture needs a reason: `"no_lecture": {"sec:proof": "long derivation, book only"}`.
- Division of work: the lecture carries intuition, moving pictures and the main example; the book carries every step, the
  exercises and the reference tables. The narration may send the viewer to a section by name when both are delivered together.
- Order: `p2v book` (writes the section numbers) → `p2v tts`, preview, verify, render → `p2v book --publish` (reads the times).
  The check warns when the times in the book are older than the narration.

## Writing rules
- A chapter opens with `> one sentence that says what the chapter shows` and the question it answers. No learning-goals list.
- Each section: a problem or question → the idea (picture or small numbers) → the precise statement → a worked example →
  what people get wrong. A `:::summary` box closes the chapter; exercises follow it.
- Say why before how. Show every step the reader's level needs; "it can be shown" is never enough when the source relies on it.
- One idea per paragraph, 2-5 sentences. Prose carries the explanation; lists are for things that are really lists.
- Before a chapter is finished, list every word, symbol and operation it uses and hold the list against `knows`: whatever is neither there nor
  explained earlier is a gap. The usual ones hide in half-sentences: determinant, trace, symmetric, "objective function", differentiating by a vector,
  "the length is 1, so ...". Put them in `terms.json` or explain them in place.
- One symbol, one meaning in the whole book (not $x_1$ for a coordinate here and for the first point there).
- A term is **bold** where it is defined, and is used only after that. English original in parentheses once ("고유값(eigenvalue)").
- Worked examples use small numbers, every step is shown, and the claim holds `checks` that recompute the result.
  Find the numbers with `p2v calc "<expr>"` before writing, not in your head.
- Figures are drawn for this book, mentioned in the text (`[[fig:x]]`) and explained there: what to look at, what it shows.
  Use a figure where a picture explains better than words: geometry, flow, structure, change. Not as decoration.
  A figure that does not fit moves to the next page and leaves a gap: put it after the paragraphs that explain it, so they fill the page.
- Symbols are formulas everywhere, also in captions, titles of boxes and the glossary: `$V_M$`, `$\hat{\mathbf x}_n$`, not V_M or x̂ₙ. Inside figures (bookfig)
  write `V_M`, `s_d`, `z_{12}`: the subscript is set as one.
- Highlight (`==...==`) at most one phrase per section: the one to remember.
- Exercises (3-6 per chapter) have complete solutions; the book collects them at the end. Turn off with `"exercises": false`.
- Lecture slides and handouts stay invisible as in `long-form.md` ("The deck stays invisible"): the book stands alone. No "the original
  lecture shows ...", "원본 강의는 ...", "원본은 ... 라고 적었지만", "원본 그래프의 모양만 옮긴": say the thing itself. Where the source is wrong, state only
  what is right; a mistake that readers make on their own may become a `:::warn` box, worded as a common mistake. A reader who
  studies next to the source can have page tags with `"source_refs": true`. Papers may be named and quoted as usual.
- Text, figures and tables are your own wording and drawing; the licensing rules (`licensing.md`) are the same as for videos.
  The cover's `credit` line names the source when it is a paper or its license asks for it.

## Markdown dialect
```
# Chapter title                       one per file, first line
> The chapter in one sentence.

## Section title {#sec:var}           numbered; the id is needed for lecture links
### Subheading

Text with **term**{def:variance}, $x_n$, ==the phrase to remember==. {c:q_var,b_mean} {p:12.1}

:::example Variance by hand {#ex:var}
1. Mean: $(1+2+6)/3 = 3$ {c:e_var}
2. ...
:::

:::exercise
Question
:::answer
Solution {c:e_q1}
:::
:::

$$ S = \frac{1}{N}\sum_{n=1}^{N} x_n x_n^{\mathsf T} $$ {#eq:cov}

![What the reader should see in it.](figures/var.svg){#fig:var} {c:e_var}

| a | b |
|---|--:|
| 1 | 2 |
Table: Caption. {#tab:x}

As [[fig:var]] shows, by [[eq:cov]] and [[sec:var]] ...
```
Boxes: `analogy`, `key`, `warn` (easy to confuse), `start` (needed beforehand), `example`, `note` (going further), `summary`,
`exercise` with a nested `answer`. Use `aligned` inside `$$` for long derivations. Korean table captions may start with `표:`.

Markers (never printed): `{c:id}` claims behind this block; `{p:id}` source point taught here; `{def:id}` term defined here.
A line of markers alone belongs to the block above it.

## Claims
Same kinds as the video (`verification.md`): `quote`, `table`, `derived`, `opinion`, `background`, `example`; no `used_in`, the
markers do that. Add `checks` to anything with arithmetic (syntax: `scripts/calc.py`):
```json
{ "id": "e_var", "kind": "example", "text": "variance of 1, 2, 6 is 14/3 ≈ 4.67", "on_screen_label": "예제",
  "checks": ["x = [1, 2, 6]", "mean(x) == 3", "sum((v - 3)**2 for v in x) == 14", "round(14/3, 2) == 4.67"] }
```
A number in the text must come from a claim cited in the same section (counts up to 10 are free).

## Figures
`figures.py` is an ordinary Python script; read the docstring of `scripts/bookfig.py` for the API (`Fig`: `box`, `arrow`, `text`, `matrix`,
`axes` with `curve`, `points`, `area`, `bars`). One function per figure, called at the end of the file. Text at 12 px or larger,
the same color for the same thing everywhere. The build fails on text that is cut off and warns about texts that overlap.

## Test reader
You are the reader in `profile.json`: you know what `knows` lists, narrowly read (someone who knows "derivatives" has not necessarily seen a derivative by a
vector), and nothing from `new`. Read the pages in order, once, as a learner, with the figures where they stand. Style is not your concern; layout is, where it stops you.
For every place where you had to stop, write a row: a word or symbol you were not told, a step you could not follow, a jump, an example that did not match the text, a
figure you could not read. `BLOCKED` = you can only go on by believing the text; `slowed` = you worked it out yourself. Write your answers to the
exercises before you open `solutions.md`. Write in the language of the book.
```
| place (chapter, section) | BLOCKED / slowed | what I did not understand | what I would have needed |
...
| exercise | my answer | solution agrees? | what was missing in the text to solve it |
...
In my own words: <each section's main idea in one sentence, from memory>
| section | FITS / TOO HARD / TOO EASY |
...
level: FITS | TOO HARD | TOO EASY          (last line; TOO HARD as soon as one section is)
```
Be honest about not understanding: that is the result this test is for. The writer fixes every `BLOCKED` row and every row that would mislead, and answers the
other rows with a fix or a reason; a summary sentence that is wrong is a finding too. A model playing the reader knows more than the reader, so solved exercises prove
little; the `BLOCKED` rows are the evidence.
