# Brief: an engine made of solids

Your folder: `swarm/engines/solids-<your-id>/`. Start by copying `swarm/engines/reference/` into it and making it yours.

The reference engine already builds the two halves in about a second and passes the judge. It frees nothing: every trapped lump is left as caught. Your job is to free them with real pieces, and stay fast.

What to add:

- **Sliders.** A trapped lump that can leave in one straight move, at any angle. The lump and the bar of steel behind it, all the way to the outside of the block, become one piece. The halves give up that steel.
- **Lifters.** A trapped lump that cannot leave in one move but can after a short step: a short move in one direction, then out along or against the pull.
- **Whatever is still trapped stays in `caught`**, with a note saying what blocks it.

How to find the direction is yours to work out. One idea that needs no feature recognition: the part walls touching a lump tell you which directions move away from all of them. Whatever you choose must work at any angle and must never look at what kind of feature it is by name.

The order the pieces leave matters and you must get it right: the judge sweeps each piece against everything that has not left yet.

Targets: all nine cases pass, as little caught volume as possible, and under 3 seconds a case measured by the judge. Report your scoreboard exactly as the judge prints it.
