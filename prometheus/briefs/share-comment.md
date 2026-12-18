# Job: comment. A Comment button in the app, and a `comment` tool

Read `share-common.md` first. Ports: 8783 and 8784.

## Build

1. **The tool `comment`** in the tool server, at every door (HTTP, MCP, command line) and in `TOOLS.md`:
   - takes `text` (the comment, in the person's own words) and `who` (optional, only what they typed);
   - saves `feedback\C-NNN.md` (next free number) beside the `prometheus` folder; if a window is connected it takes a
     picture of it as it is and saves `C-NNN.jpg` beside the note;
   - the note holds: the date and time, who (if given), the comment, then what was on screen when it was made: the
     STEP file's name (the name only, never its folder), the part, the timeline position in words, the switches,
     whether a cut is on, what is picked out, what the app last said, and the build it came from;
   - never the account name, never a folder path of the computer it runs on;
   - answers in one plain sentence ("Comment 3 saved with a picture."), with `file` and `picture` as names inside
     `feedback\`. With no window it still saves and says there is no picture. Empty text, or more than 4,000
     characters, is refused with what to do instead.
   - One new check in the self-check for it. The quick self-check must still pass.
2. **The Comment button** in the native window (`prometheus/native/src/modules/panels*`): a pill in the approved
   look, at the top right beside the home button, with a key that is not taken. It opens a small card: a box to
   type in, a name line (optional, remembered between runs), Save and Cancel. Save sends the text to the `comment`
   tool and then says in the card where it went ("Saved as comment 3 in the feedback folder") with a link that opens
   that folder. Esc closes the card.
   - While the card is open, typing never reaches the app's own keys (S, L, I, W, A, B, H, F, Space, arrows...).
   - The picture is of the window without the card over it.
   - Opening, typing and saving never move the camera or the timeline.
   - With the tool server gone, Save says so and keeps the typed text.

## Done means

- Through HTTP on your port: a comment with a window open saves a note and a picture; you opened both and they are
  right. Without a window it saves the note alone. The refusals refuse. Numbers go up and never reuse.
- A search of the saved notes finds no account name and no folder path.
- By the window's own mouse and key messages (the exe has test flags; add one for this if needed): open the card,
  type a sentence that contains the letters s, l, i, w and a space, save. The switches, the cut, the camera and the
  timeline read the same before and after. Pictures of the card open and after saving.
- The saved picture has no card on it.
- Frame times with `--spin 600 --size 1920x1080 --all-parts` are as before (median under 4 ms, none over 33 ms).
- Clean build with no warnings; quick self-check passes with your new check in it.

Not yours: `.gitignore`, `CMakeLists.txt`, anything under `prometheus/package/`, the start files.
