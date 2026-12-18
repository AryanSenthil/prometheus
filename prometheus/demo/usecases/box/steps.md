# Case 1, the box with no draft on its walls: every step, as run on port 8773

Each row: what the engineer would say; the tool call that answered it; wall-clock seconds for the call (this machine was shared with other builders, so timings are noisy); the strict judge on the session folder right after (`swarm/judge/strict.py check`, "-" where nothing was rebuilt or the step was not judged); the app's first sentence back.

| # | Engineer | Tool call | s | Strict | App's first sentence |
|---:|---|---|---:|---|---|
| 1 | Open the skew-sliders box. | `open_file` `{"path":"C:/Users/<user>/Documents/prometheus/.swarm/b2/usecase/examples/skew-sliders.step"}` | 1.7 | - | Opened skew-sliders.step: 1 part, read in 1.57 s. |
| 2 | Pull it straight up, plus Z. | `set_pull` `{"direction":[0,0,1],"why":"The box opens straight up."}` | 0.5 | pass, 2 caught | Pull for skew-sliders set to +Z (d1). |
| 3 | Which are the four outer walls? | `faces` `{}` | 0.65 | - | skew-sliders: 43 faces. |
| 4 | Put a slider on the -X wall, straight out of it, so it needs no draft. | `add_slider` `{"faces":[0],"direction":"face","why":"No draft on the outer walls, for looks."}` | 0.22 | pass, 2 caught | Slider-1 forms the whole face, 1,960 mm², and leaves -X before the cavity and core. |
| 5 | Put a slider on the +Y wall, straight out of it, so it needs no draft. | `add_slider` `{"faces":[2],"direction":"face","why":"No draft on the outer walls, for looks."}` | 0.21 | pass, 2 caught | Slider-2 forms the whole face, 3,080 mm², and leaves +Y before the cavity and core. |
| 6 | Put a slider on the +X wall, straight out of it, so it needs no draft. | `add_slider` `{"faces":[4],"direction":"face","why":"No draft on the outer walls, for looks."}` | 0.2 | pass, 2 caught | Slider-3 forms the whole face, 1,960 mm², and leaves +X before the cavity and core. |
| 7 | Put a slider on the front -Y wall, with the two bosses, straight out of it, so it needs no draft. | `add_slider` `{"faces":[6],"direction":"face","why":"No draft on the outer walls, for looks."}` | 0.64 | pass, 2 caught | Slider-4 forms 2,785 of 2,810 mm² and leaves -Y before the cavity and core. |
| 8 | What is still caught, and how can each come out? | `caught` `{}` | 0.1 | - | 2 lumps caught, 492.6 mm³ on skew-sliders. |
| 9 | Free the first angled hole the way you proved. | `free_lump` `{"lump":"caught-1","way":1,"why":"Free the angled hole its proved way."}` | 0.6 | pass, 1 caught | (Slider from caught-1 going +X 20°, recorded as d6.) Made slider-5, which frees all 287.7 mm³. |
| 10 | And the second hole, its proved way. | `free_lump` `{"lump":"caught-2","way":1,"why":"Free the angled hole its proved way."}` | 0.47 | pass, 0 caught | (Slider from caught-2 going -Y 20°, recorded as d7.) Made slider-6, which frees all 204.9 mm³. |
| 11 | In what order does it open now? | `view` `{}` | 0.07 | - | The window is not connected. |
| 12 | Read me the list. | `decisions` `{}` | 0.08 | - | 7 entries in the list, 7 decisions in force. |
| 13 | Take the four walls out first, then lift the top off. | `set_step` `{"piece":"cavity","step":1,"why":"Walls first, then the top lifts off."}` | 0.12 | pass, 0 caught | The cavity now opens at step 1, before core. |
| 14 | Now try it the other way: the top lifts off first, then the walls come out. | `set_step` `{"piece":"slider-1","step":2,"why":"Top first, then the walls."}` | 0.08 | - | Only the cavity and core can be reordered here. |
| 15 | (agent) Take back d7 so the piece can be added again with a step. | `undo` `{"decision":"d7"}` | 0.13 | - | Undone: slider from caught-2 on skew-sliders, -Y 20° (d7). |
| 16 | (agent) Take back d6 so the piece can be added again with a step. | `undo` `{"decision":"d6"}` | 0.15 | - | Undone: slider from caught-1 on skew-sliders, +X 20° (d6). |
| 17 | (agent) Take back d5 so the piece can be added again with a step. | `undo` `{"decision":"d5"}` | 1.39 | - | Undone: slider on face 6 of skew-sliders, -Y (d5). |
| 18 | (agent) Take back d4 so the piece can be added again with a step. | `undo` `{"decision":"d4"}` | 0.14 | - | Undone: slider on face 4 of skew-sliders, +X (d4). |
| 19 | (agent) Take back d3 so the piece can be added again with a step. | `undo` `{"decision":"d3"}` | 1.15 | - | Undone: slider on face 2 of skew-sliders, +Y (d3). |
| 20 | (agent) Take back d2 so the piece can be added again with a step. | `undo` `{"decision":"d2"}` | 0.13 | - | Undone: slider on face 0 of skew-sliders, -X (d2). |
| 21 | Slider on the -X wall again, straight out, but it leaves after the top. | `add_slider` `{"faces":[0],"direction":"face","step":2,"why":"Top lifts off first, then the walls."}` | 0.25 | pass, 2 caught | Slider-7 forms the whole face, 1,960 mm², and leaves -X in step 2. |
| 22 | Slider on the +Y wall again, straight out, but it leaves after the top. | `add_slider` `{"faces":[2],"direction":"face","step":2,"why":"Top lifts off first, then the walls."}` | 0.23 | pass, 2 caught | Slider-8 forms the whole face, 3,080 mm², and leaves +Y in step 2. |
| 23 | Slider on the +X wall again, straight out, but it leaves after the top. | `add_slider` `{"faces":[4],"direction":"face","step":2,"why":"Top lifts off first, then the walls."}` | 0.24 | pass, 2 caught | Slider-9 forms the whole face, 1,960 mm², and leaves +X in step 2. |
| 24 | Slider on the front -Y wall again, straight out, but it leaves after the top. | `add_slider` `{"faces":[6],"direction":"face","step":2,"why":"Top lifts off first, then the walls."}` | 0.71 | pass, 2 caught | cavity cannot open with this decision. |
| 25 | Then the front wall goes first, before the top; the other three after. | `add_slider` `{"faces":[6],"direction":"face","why":"The top cannot lift before the front wall: the bosses hold it. Front wall first."}` | 0.74 | pass, 2 caught | Slider-10 forms 2,785 of 2,810 mm² and leaves -Y before the cavity and core. |
| 26 | What is still caught now? | `caught` `{}` | 0.07 | - | 2 lumps caught, 492.6 mm³ on skew-sliders. |
| 27 | Free caught-1 the proved way. | `free_lump` `{"lump":"caught-1","way":1,"why":"Free the angled hole its proved way."}` | 0.66 | pass, 1 caught | (Slider from caught-1 going +X 20°, recorded as d19.) Made slider-11, which frees all 287.7 mm³. |
| 28 | Free caught-2 the proved way. | `free_lump` `{"lump":"caught-2","way":1,"why":"Free the angled hole its proved way."}` | 0.73 | pass, 0 caught | (Slider from caught-2 going -Y 20°, recorded as d20.) Made slider-12, which frees all 204.9 mm³. |
