# Caught, option a: painted on the part

**Idea.** The part is coloured by what forms each of its faces, the way mold tools show undercut regions. Faces get a quiet tint of the cavity, core, slider, lifter or ejector that forms them, and a strong colour where caught steel sits against them: **hatched red** = caught, a way out is proved (a decision waiting); **solid crimson** = caught, no way out (a problem with the part). A small legend at the top right lists only what this part has. The caught steel itself is faint glass with an outline (its hidden part shows faintly through the part) and has no name tag. The name tags on pieces are unchanged.

**Where / why / way out.** Where: the red faces on the part. Why: hovering a red face, or the lump, shows the hover card (name, size, the engine's note), and the rest of the paint steps back. Way out: hatched or solid tells you whether there is one, the card names it ("Way out proved: lifter −Y 30°" or "No way out proved"), and the existing arrows draw it. Timeline markers and parts-bar chips use the same two treatments. The part's dot in the bar is solid if any lump has no way out, otherwise hatched. Freeing a lump turns its faces the new piece's colour (ring, one lifter made: violet).

**Specks.** The paint skips a part triangle bigger than the lump's whole surface. A lump that paints nothing, or is under 7 px on screen, gets a thin ring (dashed if a way out is proved) at its `at`. RibPlate's 0.038 mm³ speck shows as a small ring.

**Cost.** Once per result, for the current part only, cached by mesh content, so an unchanged build or a part switch back costs nothing. Body triangles go in a grid over the part's box. Each part triangle's centre is tested against the body faces in its cell that face it (plane within 0.02 mm, inside the triangle). Measured in the pane: SkewBody (3318 part tris, 3968 body tris) 16–30 ms, HookRing (2904 / 3074) 8–16 ms, the rest under 12 ms, closed pocket 0.9 ms. Every part triangle found a body on all ten parts. A hover repaints one buffer (nT×12 bytes). Drawing adds one vertex attribute and one faint pass for the caught lumps. The app needs nothing new.

**What does not work / not checked.**
- A part triangle that straddles two bodies takes one colour. Boundaries follow the mesh, not the true parting line. Small holes (SkewBody) paint only a few pixels, so the hatch reads as solid at that size.
- A way that frees only part of a lump (`whole: false`, LipCup) still counts as hatched. The card says "(part of it)".
- The mesh's smoothed normals tilt long thin triangles, so I use each triangle's own plane. The dark strips on LipCup's wall are in the main window too and are not from this option.
- The hover card is HTML, so it is not in the `picture` JPEG. The legend is drawn in the SVG overlay, so it is.
- Not checked: touch, the guess/keep flow, twenty-part files, colour-blind reading of hatch vs solid. My guess is that hatch vs solid holds up because it is a texture, not a hue.

Pictures: `caught-a-ring-hover.jpg`, `caught-a-ring-one-freed-half-open.jpg`, `caught-a-lipcup.jpg`, `caught-a-ribplate-speck.jpg`, `caught-a-pocket-no-way.jpg`, `caught-a-pocket-section.jpg`.
