# Job: comment (report)

Status: done. A `comment` tool in the tool server and a Comment button (key **C**) in the app window. Both save in
`feedback\` beside the `prometheus` folder. Nothing is sent anywhere. The build's name, "Prometheus beta v1.2", comes
from one file, `prometheus\VERSION`.

## What works (proved)

- **The tool through HTTP** (`POST /tool/comment` on a test port, server started with `--feedback` pointing at a
  scratch folder):
  - with no window: `{"text": "Before any window: does this save?", "who": "Tester A"}` gave "Comment 1 saved,
    without a picture: no window is connected." and `C-001.md` only;
  - with the app window open on the end cap, timeline at 0.5: gave "Comment 2 saved with a picture." with `file`
    `C-002.md` and `picture` `C-002.jpg`. I opened both and they were right: the note had the file name only
    (`endcap.step`), the part and its pull, "50% open", the switches, cut off, the app's last words and
    "Build: Prometheus beta v1.2". The picture showed the window;
  - refused, each with `error` and `do`: empty text ("The comment is empty."), 4,001 characters ("...one comment holds
    at most 4,000. Split it into two comments..."), and no text at all.
- **Numbers go up and are never reused.** The self-check deletes C-002 and the next comment is C-003 (there is a
  `.last-number` file in the folder for this).
- **Privacy.** Searching every saved note for the account name and for `X:\`, `\\`, `/home/` or `/Users/` found
  nothing. Everything the note gathers goes through `private()`: a path keeps only its last name, and the account
  name becomes "(account)". The person's own words and name are saved exactly as they typed them.
- **The button, driven through the window's own messages** (`--section-test`, box session, 1920x1080). First the
  timeline was stepped twice and a cut laid on the cavity. Then: C opened the card. Key presses S, L, I, W, A, B, H, F,
  Space, Right and Left were sent, plus a typed sentence with s, l, i, w and spaces, then a click on Save. The card
  said "Saved as comment 1 in the feedback folder, with a picture." The switches, the cut (on, same normal), the
  camera, the timeline (0.333), the parts bar, highlight and play state were identical in all five records (before,
  card open, typed, saved, closed). None of those keys reached the app.
  - The saved picture has no card in it (`pictures/fb-4-saved-picture-no-card.jpg`). The card is still drawn in
    that one frame, but see-through.
  - Esc closed the card. The folder link was clicked with `--test panels.no_explorer=1`, so it was recorded and not
    opened.
  - Tool server stopped mid-run: Save said "The tool server is not answering, so this was not saved. Your words are
    still here..." The text was still there after Esc and C reopened the card (`fb-5-server-gone.png`).
- **VERSION.** The note's "Build" line is the line in `prometheus\VERSION`. The window title is
  "skew-sliders.step · Prometheus beta v1.2" with a file open and "Prometheus beta v1.2" with none (the title already
  used " · "). With the file moved away for one run: "Prometheus, development copy" in the note, and
  "skew-sliders.step · Prometheus" / "Prometheus" in the title.
- **MCP description:** it tells the agent to save the person's words unchanged, never summarised or improved, and to
  send `who` only if the person gave a name.
- **Frame times** (`--spin 600 --size 1920x1080 --all-parts`, demo, frame work): before the change, median 1.83 ms
  and worst 3.31 ms. After: three runs with medians 2.38, 2.20 and 1.95 ms, worst 7.36 ms. No frame over 33 ms. The
  frame interval is 16.7 ms (vsync).
- A clean build gives no warnings. The quick self-check passes 32 of 32, including the new `comment-saved`.

## What does not work / known

- Keys sent by the test harness put each letter in the box twice ("sslliiww"). The posted WM_KEYDOWN seems to give
  two characters. A typed sentence (WM_CHAR) came in once. I did not track this down. A real keyboard was not tried.
- After a click on the folder link, the text box loses focus: click in the box before typing again. Keys still never
  reach the app while the card is open.
- If the server runs with `--feedback` elsewhere (tests only), the window's folder link still opens `feedback\`
  beside the `prometheus` folder.

## Not checked

- A real hand on a real keyboard and mouse, and IME or non-Latin typing.
- Explorer actually opening from the link (not clicked for real).
- The browser window: it has no Comment button. The tool works with it (it reads the same state fields), but that
  was not run.
- 100% screen scale and narrow windows: the pill goes to icon only under 640 CSS px. Not pictured.

## Files changed

- `prometheus/app.py`: the tool, `private()`, `timeline_words()`, `build_words()` (reads `prometheus/VERSION`), and
  `--feedback` (tests only).
- Panels module: `native/src/modules/panels.cpp` (pill, card, title), `panels_icons.cpp` (`i-comment`), new
  `panels_comment.h/.cpp` (the HTTP call on its own thread).
- Outside those two areas:
  - `prometheus/VERSION` (new; the owner's request, byte for byte as the package job writes it);
  - `prometheus/TOOLS.md` (the tool's row);
  - `prometheus/native/README.md` (notes under Panels);
  - `TESTING.md` ("How to leave a comment" now names the button and the feedback folder);
  - `prometheus/tests/checks_comment.py` (new) and `prometheus/tests/run.py` (one import, one line in the list): the
    new check.
- No core native file was changed.

## After the check

The independent check (`check-share-comment.md`) found faults. What was changed, and what came back when re-run:

- **Decided, no change.** The person's own `text` and `who` are saved exactly as typed, even when they typed a path
  or a name themselves: that is what "their words unchanged" means. `TOOLS.md` says so in the tool's row.
- **1. Title.** Both results above were true. A window that can read the session's file (started with the same
  `--home`, or the owner's normal start) showed the file name. A window joined to a server with another `--home`
  never learned the file and showed only the build name. Fix: `mold.json` now carries `file` (the name only), and the
  panels read it when the window cannot.
  - Re-run, with the window started without `--home` and the title read with GetWindowText a few seconds after the
    result was shown:
    - no file open: "Prometheus beta v1.2";
    - demo session: "assembly.step · Prometheus beta v1.2";
    - `open_file` of the STEP file by full path, then `set_pull`: "skew-sliders.step · Prometheus beta v1.2".
- **2. Feedback folder that cannot be written.** The tool now refuses: "The comment was not saved: the feedback folder
  could not be written." The `do` says to free disk space or move the folder somewhere writable. A picture is never
  left without its note.
  - Re-run in the window, with the folder under a file: the card showed that sentence and kept the text
    (`pictures/fb-6-small-window-folder-refused.png`).
  - The self-check now tests this case.
- **3. Small window.** The card now shrinks to fit: the typing box shrinks first, then the line under the title is
  dropped, then the card moves up. It stays clear of the parts bar when there is room.
  - Re-run at 720x440 (card 87..534 by 66..431, Save at y 389) and at 640x400 (card bottom 391, Save at y 349): Save
    and Cancel are on screen (`fb-6`, `fb-8`).
  - At 640x400 the card covers the closed parts-bar button, as there is no room.
- **4. After a save.** A reopened card is fresh: no note, Cancel (not Close), the normal height. Re-run: Cancel came
  back at the same place as on a first opening.
- **5. Other scripts.** The box holds 4,000 characters of any script (16,001 bytes). Anything past that is cut by an
  edit callback, and the card says "That is the most one comment holds: 4,000 characters...".
  - Re-run: the box was started with 3,995 Cyrillic letters (new test setting `panels.comment_prefill`) and 10
    letters were typed. 5 were taken, the card said so (`fb-7-limit-4000.png`), and the saved note held exactly
    4,000 characters.
- **6. Faked headings.** The text is written as a block with every line indented four spaces, under a line that says
  so. The self-check now saves a text holding "## On screen when it was made" and a fake Build line: the note still
  has one heading and one Build line.
- **Doubled letters.** One-line fix in the harness (`section.cpp`): the key-up message is now posted with lParam
  0xC0000001, as a keyboard sends it. Re-run: each key typed once ("sliwabhf"). The card, switches, cut, camera,
  timeline and title were unchanged across open, typing, save and close, as before.
- **Re-runs:**
  - clean build: no warnings;
  - quick self-check: 32 of 32 this time (`engine-ways-deferred` passed);
  - nothing of mine is left running, and ports 8783 and 8784 are free.
- **Files changed since the first report:**
  - `app.py`: refusal, indented block, `file` in `mold.json`;
  - `checks_comment.py`;
  - `panels.cpp`;
  - `panels_comment.h/.cpp`: the file-name fetch;
  - `section.cpp`: one harness line, outside my module, asked for by the check;
  - `TOOLS.md`;
  - `native/README.md`.
- **Not fixed / not checked:**
  - the typing box does not wrap long lines;
  - a real keyboard, IME and Explorer opening were still not tried.
