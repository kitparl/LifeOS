# DSA pattern explainers

One folder per pattern. The **Explain** button on `/dsa/patterns/<slug>` opens `<NN>-<slug>/index.html`
(`NN` and `slug` come from the pattern catalog). A page also works when opened directly in a browser.

```
pattern/
  _shared/explainer.js, explainer.css   engine: 3D scene, animation, controls, themes, fit to screen
  01-two-pointers/index.html            everything about this lesson: story, code, steps, input, comparison
  01-two-pointers/<anything>.html       room for more pages, e.g. one per problem
```

- **Change one lesson:** edit only its `index.html`. **Change the look of all:** edit `_shared`.
- **Add a problem page:** copy the pattern's `index.html` next to it, e.g. `01-two-pointers/3sum.html`.

## Lesson format: `Explainer({...})`

| Key | Meaning |
|---|---|
| `n, name, problem, time, space` | Header and complexity |
| `idea` | `title, story, map [[real, code]], trick, when [], trap` |
| `inputs, parse(raw), random()` | "Your input" fields. `parse` validates and throws `bad(...)` with a readable message |
| `choices` | Move buttons `[label, sub, tone]` |
| `code` | Java. End a line with `//@tag` so that steps can highlight it by name |
| `run(input)` | Returns the list of steps |
| `slow, fast` | Compare tab: `name, big, count(input, steps), grow(n)` |

A step is `{ s: scene items, t: title, m: message, c: tone, l: code tags, p: index of the right choice, v: variables, e: equation, ch: own choices }`.
Scene items (`Box, Ball, Pin, Text, Tile, Link, Row`) need a unique `id`. Keep the id the same between steps and the
engine animates the move. Tones: `a` teal, `b` orange, `g` green, `r` red, `p` purple, `y` yellow, `n` neutral.

## Languages

Every text a reader sees is written as `tr('English', 'Hinglish')`, right where it is used. Input errors use
`throw bad('English', 'Hinglish')`, and words inside an equation use `op('English', 'Hinglish')`. A plain string shows the same in both.
English is the default. The app saves the reader's choice in their account (preference `dsa-explainer`) and passes it as `?lang=hi`.
A page opened on its own remembers it in the browser.

Nothing may scroll. Text shrinks to fit, so keep a message under about 170 characters and code under 48 columns and 20 lines.

## MCP

Excluded on purpose: these are static, interactive teaching pages with no user data and no API, so there is nothing for a tool to read or write.
