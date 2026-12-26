# DSA pattern explainers

One folder per pattern, with one more page for each problem that has its own lesson. The **Explain** button on `/dsa/patterns/<slug>` opens `<NN>-<slug>/index.html`
(`NN` and `slug` come from the pattern catalog), and the one on `/dsa/problems/<slug>` opens `<NN>-<slug>/<problem-slug>.html`. A page also works when opened directly in a browser.

```
pattern/
  _shared/explainer.js, explainer.css   engine: 3D scene, animation, controls, themes, fit to screen
  01-two-pointers/index.html            everything about this lesson: story, code, steps, input, comparison
  01-two-pointers/3sum.html             the lesson of one problem (every problem of the catalog has one)
```

- **Change one lesson:** edit only its own HTML file. **Change the look of all:** edit `_shared`.
- **Add a problem page:** copy a problem page, name it after the problem's slug, and add the slug to
  `frontend/src/app/features/dsa/models/explainer-pages.ts`. The Explain button appears only for listed problems.

## Lesson format: `Explainer({...})`

| Key | Meaning |
|---|---|
| `n, name, problem, time, space` | Header and complexity. `n` is the pattern number, left out on problem pages |
| `idea` | `title, story, map [[real, code]], trick, when [], trap` |
| `inputs, parse(raw), random()` | "Your input" fields. `parse` validates and throws `bad(...)` with a readable message |
| `choices` | Move buttons `[label, sub, tone]` |
| `code` | Java. End a line with `//@tag` so that steps can highlight it by name |
| `run(input)` | Returns the list of steps |
| `slow, fast` | Compare tab: `name, big, count(input, steps), grow(n)` |

A step is `{ s: scene items, t: title, m: message, c: tone, l: code tags, p: index of the choice this step's own title describes, v: variables, e: equation, ch: own choices }`.
Scene items (`Box, Ball, Pin, Text, Tile, Link, Row`, `Slide`, `Notes` for windows, `Chain`, `LoopAt`, `Wires` for linked lists, `TimeLine` for intervals, `Shelf` for heaps, `Halves` for a binary search on a list, `Answers` for a search on the answer, `Tree` for a tree of choices, `Memo` for a table of saved answers, `Seats` for cyclic sort, `Graph` for arrows between things, `Net` for a graph of any shape, `Board` for a grid, `BinaryTree`, `Lanes` and `Trie` for trees,
`Pile`, `Queue` and `Dict` for a stack, a queue and a map, `Bars` and `Tally` for heights and counts, `Forest` for union find, `Digits`, `Bits` and `Addition` for numbers, `Plane` for points, `Go` for an arrow that shows what this step does) need a unique `id`. The comment above each helper in `explainer.js` lists its options. Keep the id the same between steps and the
engine animates the move. It also draws an arrow by itself when a box changes its row or two boxes swap; use `Go` when something
is copied, or when the scene has links of its own. `tell: true` hides an item, and `told` a tone, until a quiz question is answered. `Guess(right, ...wrong)` makes the choices for a "which number?" question. Tones: `a` teal, `b` orange, `g` green, `r` red, `p` purple, `y` yellow, `n` neutral.

On a problem page the Java method is the problem's own signature, input keys are its parameter names, and the last step
has `v: { answer }`, so that the page can be checked against the seed tests.

## Languages

Every text a reader sees is written as `tr('English', 'Hinglish')`, right where it is used. Input errors use
`throw bad('English', 'Hinglish')`, and words inside an equation use `op('English', 'Hinglish')`. A plain string shows the same in both.
English is the default. The app saves the reader's choice in their account (preference `dsa-explainer`) and passes it as `?lang=hi`.
A page opened on its own remembers it in the browser.

Nothing may scroll. Text shrinks to fit, so keep a message under about 170 characters and code under 48 columns and 20 lines.

## MCP

Excluded on purpose: these are static, interactive teaching pages with no user data and no API, so there is nothing for a tool to read or write.
