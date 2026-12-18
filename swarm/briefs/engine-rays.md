# Brief: an engine that thinks in rays

Your folder: `swarm/engines/rays-<your-id>/`.

The owner suggested raycasting because speed matters more than precision. Explore that honestly: decide what can leave in a direction by looking along it, the way a depth image does, instead of cutting solids for every question.

The contract still asks for closed solid meshes at the end, because the judge measures solids. How you get there is yours: rays can decide which steel belongs to which piece and which direction frees a lump, and a small number of solid operations can then build the pieces. `swarm/engines/reference/` shows the formats and passes the judge while freeing nothing.

What to deliver:

- Halves, sliders at any angle, lifters (a short step, then out), and `caught` for whatever is left, with a note.
- An honest measure of what rays cost you: where the grid or ray spacing hides a small catch, and how small.
- If rays can answer "what is caught if I pull from here" in a few milliseconds, say so and show the number. The window could then show it live while the engineer turns the view. That would matter a great deal to the owner.

Targets: all nine cases pass, as little caught volume as possible, and as fast as you can make it. Under 1 second a case would be a real result. Report your scoreboard exactly as the judge prints it.
