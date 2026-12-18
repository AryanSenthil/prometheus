# Caught, option b: show what holds it

Idea: a caught lump has no name tag. From points inside it, soft red strands run along +pull and -pull to the part faces that stop them, and small patches mark where they land. A proved way out is a hollow green arrow leaving the lump. "Blocked up and down, free this way" reads as one picture.

- Where: the lump itself (solid red), a locator ring for tiny ones (RibPlate speck keeps a small ring and a small arrow).
- Why: the column and landing patches; the hover card adds "part above (+Z) in the way after 0.1-17.4 mm / below ...", plus the engine's note.
- Way out: hollow green arrow (best way always; all ways with labels when selected). No way: darker crimson lump, a barred circle, no arrow, darker timeline marker with hatch, dark dot in the parts bar. Timeline markers and bar dots of lumps with a way carry a small green dot.
- When columns show: full column for the selected or hovered lump, and for all lumps when there are two or fewer (not tiny ones). Others show five hairlines to their landing dots plus the arrow, so six lumps on the ring do not turn to mud.

Cost: about 30 rays per direction per lump against the part mesh, run once per lump when first drawn and cached; a few ms on the demo parts. Nothing new from the app.

Does not work well: the lump is often a thin slab, so the column is mostly the steel's own footprint; the big LipCup ring is busy (landing patches overlap); strands are sample points, not an exact sweep, so a gap between samples can be missed; "open" strands run to the block edge and only fade. The part is opaque, so landings on the far or underside are hidden unless section or hide is used.

Not checked: RibPlate after the final speck-scaling change (picture `caught-b-ribplate-before-fix.jpg` is before it), mold part-way open and freed lumps (lumps do not move, columns are static), touch.
Pictures: caught-b-hookring, -lipcup, -skew, -closed-pocket (.jpg).
