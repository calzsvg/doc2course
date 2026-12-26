# Lecture series

Read this, after `long-form.md`, when a course (several decks, or one deck in several parts) becomes a series of videos, above all one
for the public. It is the way finished series were made; follow it so that a new lecture looks and sounds like the earlier ones.
What belongs to one course only (series name, lecture numbers, folders, audience) goes into a project file outside the skill
(the project's `CLAUDE.md`, or `local/`) and is quoted in every BRIEF.md.

## Names
- **Lecture (강)** = one topic, usually one deck. **Part (부)** = one video of it. "장" / chapter is used only for chapters inside a video.
  Lecture numbers belong to the series: leave out an introduction deck and number the rest from 1.
- `script.json` title: `<series> N강 - <topic> K부`; without `K부` when the lecture is one video.
- First sentence, fixed: "`<series>` N강 `<topic>` K부 강의 시작할게요." Then a short hook (a question or a concrete case), then the agenda.
  Part 1 may leave out `K부`. No learning goals, no quiz, no check questions.
- Point to other lectures by number ("1강에서 본 rank"), and only to what that lecture really teaches.
- Every part has the same title card, end card, theme, voice, subtitle size and label names. Copy `common.js` and `style` from the previous
  part; do not redesign.

## Audience
- A general viewer who learns the subject, not a student of the course the deck came from: no exam, homework, "next week", course code,
  lecturer, university or logo.
- The deck stays invisible (`long-form.md`). Also do not name or cite textbooks: no titles, authors, or chapter, figure, equation or theorem
  numbers. Names that belong to the subject (Bayes, Moore's law, MIPS) are fine.
- Own wording and own drawings throughout: no sentence copied from the deck, every figure redrawn unless reuse is allowed.

## Language (Korean series)
- Subtitles and screen: 해요체, technical terms in English (`eigenvalue`, `flip-flop`), the same form every time; a short Korean gloss at first use.
- TTS text: the same sentence with those terms in Hangul and the particle that fits the sound ("아이겐밸류는", "플립플롭이"). Formulas are read
  with grouping and signs ("괄호 열고 ... 괄호 닫고", "루트 2분의 1", "마이너스 1").
- Labels on screen: 예시 (invented example), 배경 (standard knowledge), 정리 (the narrator's own summary). Each chapter ends with one card,
  one sentence: "이번 장 요약: ...".

## Depth and length
- Split by content into parts of about 20-35 minutes with 5-8 chapters. A part that runs long becomes two parts; nothing is trimmed.
- Explain every point of every content slide, then add the why, the skipped steps, a worked example with small values, and the common mistake.
- Animate the mechanism, not the bullet list: a vector moves, a truth table row lights its circuit, a token walks an edge.
- Compute, do not eyeball: every worked example, truth table, matrix, encoding and timing sum is recomputed by a script kept in the job
  folder (or `checks` in claims.json). Numbers drawn in a figure come from the same computation.

## Order of work
1. Read all page images of the deck; write the point list; fix the split into parts and the series facts in BRIEF.md of part 1.
2. Finish part 1 completely (script, check, tts, scenes, preview, verifier PASS, render) before writing part 2, and carry what the verifier
   found into the next parts. Different lectures may run side by side, at most two or three, each in its own job folders; one render at a time.
3. Before verification read the whole narration once as a viewer who has never seen a deck. `p2v check` warns about direct deck references;
   indirect ones ("다시 그림", "괄호 속 조건", "여기 적힌") only a reader finds.
4. When a rule changes later, edit the generators or script of every affected part, re-run check, tts, preview, a re-check round and render.
   The delivered MP4 must be newer than its script, its scenes and VERIFY.md.

## Texts for the video page
The skill never uploads by itself. For each video hand over a title and a description to paste:
- Title: `N강 <topic> K부 | <two to four keywords a learner would search for>` (up to 100 characters). Keywords in Korean, common abbreviations kept (SVD, MLE).
- Description: one line saying the lecture was made with AI ("AI로 제작한 강의입니다."), an empty line, "챕터", then `build/chapters.txt`.
  No hashtags, no emoji, no introduction. Credits that a license requires are added at the end.
- Chapters: the first at `0:00`, at least three, each at least 10 seconds, titles short and without internal names.
- Thumbnail: `p2v thumbs <series.mjs>` draws one per video in the same layout: lecture and part number, topic, two short keyword lines, and one
  drawing of the idea of that video; one color per lecture. The file format is explained in `scripts/thumbs.mjs`. Keep the series file next to the
  videos. Look at `sheet.png` (how it reads when small) and at each new picture; compute what is drawn. Show them to the user before use.
- Changing or publishing anything on a channel needs the user's yes for that exact list of videos.
