# CLAUDE.md

This repo is the **doc2course** Claude Code skill. Two kinds of work happen here:

1. **Making a textbook or a video** (the user gave a paper, slides, a PDF, or a topic): read `SKILL.md` and follow it. The skill folder is this
   repo's root; every command is `<repo>/p2v <subcommand>`. Jobs and videos go to the folders `p2v doctor` prints.
2. **Changing the skill itself**: keep these invariants.
   - Every frame is a pure function of time (`S.t`, `S.P(k)`); no state accumulated across frames (parallel render, preview jumps).
   - Templates draw no digits of their own: every on-screen number must be covered by `claims.json` (`scripts/check_claims.py`).
   - `scripts/p2v_paths.py` and `scripts/lib.mjs` decide folders the same way; change both together.
   - The textbook has one Markdown parser (`scripts/bookmd.py`), shared by the builder and the check; text the check cannot read must not print.
   - Page numbers, section numbers and lecture times are computed (`p2v book`), never typed; `sections.json` is what the video reads.
   - Nothing of a textbook is written before the reader was asked (`reader_problem` in `scripts/check_book.py`).
   - A topic job (`scripts/topic.py`) is one joined document: pages in use are never renumbered, and every syllabus point names source pages.
   - Tools and caches live in the tools folder (`P2V_TOOLS`), never in `~/Library/Caches` or `~/.cache`.
   - Run `./p2v test` after changes (no tools or network needed). `./p2v smoke` needs `./p2v setup` first.
   - Do not commit unless asked.
