# Brief: the list of things an agent can ask for

Your folder: `swarm/vocabulary/<your-id>/`.

The owner does not click buttons. They talk to an AI agent, and the agent uses tools. The quality of this product is the quality of that tool list: what each tool is called, what it takes, and what it gives back. Each answer must be short and factual, so the agent can talk it through with the engineer.

Deliver:

1. **`TOOLS.md`**: the tool list. For each tool: its name, one line on what it is for, what it takes, what it returns, and one worked example. Cover at least: open a file and list its parts; set or change a pull (as numbers, as "the way the view is looking", as "straight out of this face", as "along this hole"); build; what is caught and on what; make a slider or a lifter from a caught lump in a given direction; add an ejector pin at a point in a direction; undo a decision; list the decisions made so far; switch part; open and close the mold; cut a section; look from a direction; highlight a piece or a face; read the face the engineer last clicked; take a picture. Keep it as small as it can be. Every extra tool is something the agent can get wrong.
2. **The list of decisions.** Design how decisions are recorded, so a session can be shown to someone else, replayed, and partly undone. This is what the engineer puts in front of their team.
3. **A working tool server** in Python using only the standard library, speaking the Model Context Protocol over standard input and output (JSON-RPC 2.0: `initialize`, `tools/list`, `tools/call`). It should really build by calling an engine's `build.cmd` (use `swarm/engines/reference/`), hold the session's decisions, and answer "what is caught" from the result. Tools that need the window may return a clear "window not connected" for now.
4. **A short transcript** in your report: an example conversation between an engineer and an agent using your tools on the `ring` case, with the real tool answers.

Decisions belong to the person. A tool must never pick a pull, add a piece or change the part by itself. It may report what is caught and what directions would free it.
