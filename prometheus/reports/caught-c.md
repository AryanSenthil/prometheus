# Caught, option C: numbered issues, with ways out to try before deciding

Idea: caught steel is a short list of open issues. Each lump gets a small numbered pin on the model (no tag), and one compact panel (top right, only when something is caught) lists them by number: size, the engine's reason in a few words, and its proved ways out as chips ("slider +X 20°", "lifter +Y 30°, then +Z"). Resting the cursor on a chip plays a ghost of the lump sliding out that way (a lifter leans along its own direction, then rides out with the cavity or core), with a dashed path; it runs twice (3 s) and ends by itself, or at once on leaving the chip. It moves no piece, not the timeline, not the camera.

- Where: the numbered pin on the lump; row, parts-bar row and timeline marker carry the same number; hovering any of them lights the others.
- Why: the reason sits in the row ("held above and below along the pull"); when every lump has the same reason it is said once under the header ("All held above ...").
- Way out: round red pin and chips = a decision waiting; dark square pin, dark marker and the words "no way out" plus the reason ("closed in on every side") = a real problem with the part. A chip says "frees 33%" when only a share comes free.
- Speck (RibPlate, 0.038 mm3): small hollow pin and marker, size shown as 0.038 mm3, row identical but not louder.
- Timeline and parts bar: numbered round markers (dark square when no way out), parts-bar rows "Issue 3 · 630 mm3", the part's red mark is a count.

Cost: nothing from the app; everything is from mold.json (`note`, `ways`, `at`) and the lump STLs. One extra mesh draw only while a preview runs. Pictures: reports/caught-c-1..6-*.jpg.

Does not work / not checked: the pin sits on the engine's `at` point, so for a lump buried inside the part (closed pocket) it floats on the part's surface; two pins on a very crowded part could overlap (no nudging); the preview's travel length is a guess (1.25x the lump's size), only the direction is the engine's; the ghost of a big ring (LipCup) is busy; the hover card on a lump is kept but now says "Issue N"; narrow windows (under about 900 px) were not checked and the panel may meet the parts bar. Preview hold for pictures: `prometheus.preview(n, way, phase)`.
