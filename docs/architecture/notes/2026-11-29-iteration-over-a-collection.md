# Iteration over a collection in a graph

- **Date:** 2026-11-29
- **Trigger:** session `2026-11-28-investigation-4`: the per-section judge of the documentation digest
  was built from existing components as a loop inside the page loop, and its cost and its failures
  came from how a loop is written today.
- **Status:** `open`
- **Affected:** ADR 006 (transitions and their guards), ADR 010 (the node cap), `init_deque_param`,
  `set_param_from_deque`

## The observation

A loop over the items of a collection is written by hand in every workflow: a node seeds a deque, a
node pops its front into a parameter, a guard routes the empty deque out, the body runs, a transition
leads back to the pop. The trial definitions of the judge needed six nodes for it per page
(`INIT_SEC_Q`, `POP_SEC`, `ROT_SEC`, `POP_NUM`, `ROT_NUM`, `IS_END`) and walked a fixed queue of 81
slots, rotating it, since no component wrote the section numbers of a page into a parameter and a
deque could not be created again inside the outer loop. About 65 s of a 220 s run went to those
function nodes. Session `2026-11-29-architecture-1` closed the two gaps with components (a deque that
may be created again, the section numbers written to a parameter); the hand-written loop remains.

## The idea

A construct that names the loop instead of spelling it: working form a node field
`for_each: {"items": "${param.sections}", "as": "section", "body": "JUDGE"}`, expanded at build time
into the nodes above, the way `validators` expands into leading failure transitions.

## Competing options

- **Build-time sugar** expanding to the existing nodes: no runtime change, the journal shows the
  expanded nodes, the node cap still counts every visit.
- **A runtime construct** the engine iterates itself: shorter journals, but a second control-flow
  concept beside transitions, which the purpose of the engine keeps single.
- **Nothing**: the components of `2026-11-29-architecture-1` cut the loop to three nodes, and a
  shipped authoring skill (phase 3) writes the pattern for the author.

## Open questions

- Which scenario beyond the digest asks for it: the folder walks of the shipped templates already
  use the deque pattern without complaint.
- How a body of several nodes is delimited, and how a failure inside it leaves the loop.
