# Check of the comment job (independent)

Verdict: partly holds. The tool, the three doors, the button, the picture and the name all work as claimed. Four faults
and one claim that did not reproduce (below).

## Confirmed (each by running it)

1. Clean build (build folder deleted, rebuilt: 21 files compiled, 26 s): exit 0, no warnings.
2. Tool through HTTP, own server on a test port with `--feedback` pointing at a scratch folder.
   - No window: note only, "Comment 1 saved, without a picture: no window is connected."
   - Window on the box demo: "Comment 1 saved with a picture." I opened note and picture. The picture is the window as it
     was (parts bar, pills, Comment pill, model, timeline), no card on it.
   - Refused with an error and a "do": empty, spaces only, missing, non-string text, 4,001 characters, `who` as a list,
     `who` of 81 characters. 4,000 characters is saved.
   - Quotes, line breaks, Markdown, German, Japanese, Russian and an emoji are kept as typed (UTF-8).
   - 8 comments at once without a window gave 8 different numbers; 3 at once with a window gave 3 numbers and 3 pictures.
   - After the newest note and picture were deleted the next number was still new (15, not 14); with the
     `.last-number` file also deleted it went to max+1.
3. Note content matches the brief: date and time, who, comment, STEP file name, part and pull, timeline in words,
   switches, cut, picked out, the app's last words, build. A STEP file opened by its full path shows only
   `skew-sliders.step`. No account name and no folder path in any note made by the tool from screen state.
4. Notes land in `feedback`. See fault 2 for an unwritable folder.
5. Doors: `tools/list` over stdio (MCP) and `tool.py --list` both show 18 tools including `comment`; `TOOLS.md` has 18
   rows. Arguments match everywhere (`text` required, `who` optional). A call through the MCP door and one through
   `tool.py` both saved. The description tells the agent to save the words unchanged and to send `who` only if a name
   was given.
6. Button, by scripted window messages (1280x720, box session, cut laid, timeline at 0.333). Button and key C open the
   card; typed text, Save, Cancel, Esc all work. Before, during and after: switches, cut (same normal and depth),
   camera (`from`, `target`, yaw, pitch), timeline, hidden and highlight unchanged. Key C with the section's distance
   box focused does not open the card. Key C with the card open does not reopen it. App keys S L I W A B H F Space and
   arrows did nothing while the card was open. Server stopped: Save says "The tool server is not answering, so this was
   not saved. Your words are still here..." and the text was still there after Esc and reopening.
   At 1280x720 the card (top 66 to bottom 484, 525 after saving) fits and does not touch another panel except the model
   and, after saving, it just clears the cut bar.
8. Name: with `VERSION` present, window title and note's build line are "Prometheus beta v1.2". With the file moved away:
   title "Prometheus", note "Prometheus, development copy". File restored, hash identical (21 bytes).
9. `--spin 600 --size 1920x1080 --all-parts`, nine-part demo, two runs: frame work median 1.84 and 1.90 ms, worst 4.88 and
   5.08 ms, 0 frames over 33 ms. Frame interval (vsync) had 1 and 4 frames over 33 ms (worst 34 and 39 ms) while other
   programs were running; that is not the frame work.
10. Quick self-check: 31 of 32. `comment-saved` passes. `engine-ways-deferred` failed three times, also alone, with
   "ways() status is partial"; it fails the same way on a copy of the committed base (`git archive HEAD`), so it is not
   caused by this change (most likely machine load). The builder's 32 of 32 did not reproduce here.
   The new check is real: it runs `Tools.run('comment', ...)` with a fake window at the bridge, and checks files, numbers,
   build line, account name and paths, and a 5,000-character refusal through HTTP. It would fail with the tool broken. It
   does not test `who` or the text for the account name.
11. Left behind: nothing running; ports 8794 and 8795 free. No `feedback` folder in the worktree (all tests used scratch
   folders). No `prometheus-panels.json` created. All my files are in the scratch folder.

## Faults

1. The person's own words are saved raw, so a note can hold the account name or a folder path. Steps: `comment` with
   text "my folder is a drive path ending in x.step and <account> said hi", or `who` = a full path. Both are
   written as is. The on-screen part goes through `private()`; `text` and `who` do not. The brief says never the
   account name, never a path. The builder's report says this is on purpose. A tester pasting an error message with a
   path would leak it.
2. Unwritable `feedback` folder gives a bad answer. With `--feedback` pointing under a file the answer is "Something went
   wrong in comment." with `error` "FileExistsError: [WinError 183] ..." and the advice "Call decisions to see where the
   list stands, then try again or undo the last decision." (the generic wrong advice). The window's card would show
   that. A read-only attribute on the folder did not block writing (Windows). If the note write fails after the picture was
   written, the picture is left behind.
3. The card falls off a small window. At 720x440 the Save and Cancel buttons are below the window edge and the card
   covers the Parts bar. Ctrl+Enter and Esc still work. At 1280x720 it fits.
4. Window title never gets the file name in my runs. The report says "skew-sliders.step · Prometheus beta v1.2" with a file
   open. With a session loaded, and with `open_file` of the STEP file then `set_pull` (result shown), the title stayed
   "Prometheus beta v1.2" (read with GetWindowText, and in the exe report). The code that sets it is the old condition
   (`S.stepFile != titleFile_` in `resultArrived`). I did not build the base to see whether it is older. The brief only
   asks that the title show the build name, which it does.

Smaller: after a save the card, reopened, says "Close" instead of "Cancel" and is shorter (the saved state is kept);
the box holds 4,000 bytes, not characters, so about 2,000 Cyrillic or Japanese letters at most, silently cut, while the
tool allows 4,000 characters; a comment holding a line like "## On screen when it was made" can fake the note's
structure.

## Item 7: why test-harness keys land twice

Cause (found by reading, then proved with a small Windows call): the scripted harness posts `WM_KEYDOWN` and then
`WM_KEYUP` with `lParam` 0 (`section.cpp`, steps `key` and `type`). The message loop calls `TranslateMessage` on every
message (`main.cpp`). `TranslateMessage` turns a `WM_KEYDOWN` into a `WM_CHAR`, and also a `WM_KEYUP` whose `lParam`
bit 31 (the "key is going up" flag) is clear. The harness's up message has that bit clear, so each letter makes two
`WM_CHAR`, and ImGui (`ImGui_ImplWin32_WndProcHandler`, called first in `wndProc`) adds a character for each. A
`WM_CHAR` posted directly (the `type` step) makes one. Proof: calling `TranslateMessage` on a message-only window,
`WM_KEYDOWN` lParam 0 gave 1 `WM_CHAR`, `WM_KEYUP` lParam 0 gave 1, `WM_KEYUP` with lParam 0xC0000001 (what a keyboard
sends) gave 0. A real keyboard therefore types each letter once: I am quite sure (about 90 percent); I could not press
real keys here. Not a bug in the card. The test's `type` step also ends with a doubled newline for the same reason.

## Not checked

A real keyboard and mouse; IME and non-Latin typing in the window; Explorer opening from the link (clicked with the
no-explorer test switch only); the browser window (no button there); 100 percent scale; a deny-ACL folder (only a
folder blocked by a file); whether the title fault is older than this change.
