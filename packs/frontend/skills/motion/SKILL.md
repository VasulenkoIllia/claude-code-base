---
name: motion
description: "Анімація вебінтерфейсу в React на Motion (framer-motion): появи, переходи, модалки, списки, жести, drag, скрол. Web only: never for React Native, Expo or Reanimated. Use when adding or fixing an animation, a transition, a gesture or drag in a React or Next.js web UI, setting up motion tokens or reduced motion, or when an exit animation does not play."
license: MIT
---

# Motion in React

How to build UI animation in React with the Motion library: the shared tokens, the rules for performance, reduced motion and server rendering, and where the patterns are. Whether an element should move at all is a design decision (`frontend:frontend-design`); this skill is about building it well.

## Before writing code

- The library is the one the project has. `motion` (import from `motion/react`) is the current package; `framer-motion` is its earlier name, with the same components and hooks. A project on `framer-motion` takes every import of the examples from `framer-motion` (`motion/react-client` is `framer-motion/client` there). Moving it to `motion` is a dependency change for the owner to decide, and the two packages are not mixed in one tree.
- A project with no animation library: a hover, a fade or a small transition is plain CSS. Adding `motion` is a new dependency: name it and go by the project's rules on dependencies.
- The rules of the project and of the owner win. A design system or motion tokens the project already has replace the numbers below, and the check of a visual change in the browser (the phone too) stays as the project's rules say.
- Stay inside the task. A project with no root `MotionConfig` or no tokens module: say so. The provider and the tokens module are added when the task asks for them or the owner agrees; until then the new animation branches on `useReducedMotion()` and keeps its numbers next to the component.
- The class names in the examples are Tailwind. A project without it writes the same in its own styles and does not add Tailwind.
- Reference files, read the one the task needs:
  - `references/patterns.md`: button, list stagger, content swap, dialog, toast, page transition, scroll reveal and progress, expanding card, shared element.
  - `references/advanced.md`: drag and reorder, swipe to dismiss, text and number animation, SVG, values linked to scroll, sequences with `useAnimate`, loaders.

## When motion earns its place

Motion does at least one of these, or it goes:

- guides attention;
- communicates a change of state;
- keeps spatial continuity (where a thing came from, where it went).

Responsiveness outranks smoothness: an animation that delays input is worse than none.

## Rules

1. One import path in the tree, the project's one (see above).
2. Animate `transform` (`x`, `y`, `scale`, `rotate`) and `opacity`. Layout properties (`width`, `height`, `top`, `left`, `margin`, `padding`) make the browser lay the page out again on every frame: for a change of size or position use the `layout` prop, which Motion animates through transforms. An isolated element with few children can be an exception (a disclosure that opens to `height: "auto"` is the usual one); check it on a slow device.
3. Reduced motion is handled once, at the root, where the project has the provider or the owner agreed to add it: `<MotionConfig reducedMotion="user">` turns off transform and layout animations for people who ask for less motion and keeps opacity and color. In Motion 14 the `animate` of `useAnimate` follows it too (an older version: check). It does not reach a value bound through `style` or the standalone `animate()`: those, a parallax and an autoplaying loop branch on `useReducedMotion()`, and so does every new animation in a project without the provider. CSS animations get the `prefers-reduced-motion` media query.
4. Server rendering: Motion renders the `initial` state on the server, so `initial={{ opacity: 0 }}` gives no hydration error, but the content stays invisible until the script runs. Content of the first screen, and anything that has to be readable without JavaScript, gets `initial={false}` or no enter animation.
5. Next.js App Router: a file with Motion hooks, state or event handlers is a client component (`"use client"`). A server component that only needs a `motion.div` imports `* as motion from "motion/react-client"` and passes it plain values, no functions. A Vite app needs neither.
6. `window`, `document` and `navigator` are read in an effect or an event handler, not at module level and not while rendering: a `typeof window` check that changes what is rendered makes the server and the browser disagree.
7. Durations, easings, distances and springs live in one module and components import them: the project's own module, or the tokens below once the owner agreed to add them. With neither, the numbers stay next to the component. A one-off number inside a component is a smell, not an error: move it to the tokens when it repeats.
8. Where the bundle size matters: `LazyMotion` with the `m` component in place of `motion`. The `domAnimation` features cover animations, variants, exit and hover, press and focus; drag and layout animations need `domMax`. With `strict`, a `motion` component left inside throws.

## Choosing a duration

| Token | Use when |
| --------- | -------------------------------------------- |
| `instant` | Tooltip show/hide, focus ring, badge update |
| `fast` | Button feedback, icon swap, chip toggle |
| `normal` | Modal open, card expand, page element enter |
| `slow` | Hero entrance, full-page transition |
| `crawl` | Deliberate storytelling; use sparingly |

## Choosing a spring

| Preset | Use when |
| --------- | ------------------------------------------ |
| `snappy` | Default UI: buttons, chips, nav items |
| `gentle` | Cards, modals, panels landing softly |
| `bouncy` | Playful moments: empty states, onboarding |
| `instant` | Tooltips, popovers, dropdowns |

## Tokens

Defaults for a project that has none. The `@/` alias in the examples stands for the project's own path.

```ts
// lib/motion-tokens.ts
import type { Transition } from "motion/react"

type CubicBezier = [number, number, number, number]

export const motionTokens = {
  duration: {
    instant: 0.08,
    fast:    0.18,
    normal:  0.35,
    slow:    0.6,
    crawl:   1.0,
  },
  easing: {
    smooth: [0.22, 1, 0.36, 1],
    sharp:  [0.4, 0, 0.2, 1],
    bounce: [0.34, 1.56, 0.64, 1],
    linear: [0, 0, 1, 1],
  } satisfies Record<string, CubicBezier>,
  distance: {
    xs: 4,
    sm: 8,
    md: 16,
    lg: 24,
    xl: 48,
  },
  scale: {
    subtle: 0.98,
    press:  0.95,
    pop:    1.04,
  },
}

export const springs = {
  snappy:  { type: "spring", stiffness: 300, damping: 30 },
  gentle:  { type: "spring", stiffness: 120, damping: 14 },
  bouncy:  { type: "spring", stiffness: 400, damping: 10 },
  instant: { type: "spring", stiffness: 600, damping: 35 },
} satisfies Record<string, Transition>
```

## Reduced motion

```tsx
// A client component that wraps the app: rendered in app/layout.tsx in Next.js, around the root component in Vite
"use client"
import type { ReactNode } from "react"
import { MotionConfig } from "motion/react"

export function MotionProvider({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>
}
```

A project without the provider: the component branches by itself. The markup stays the same, only the movement loses its duration:

```tsx
"use client"
import type { ReactNode } from "react"
import { motion, useReducedMotion } from "motion/react"

export function RevealOnItsOwn({ children }: { children: ReactNode }) {
  const reduce = useReducedMotion()
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true }}
      transition={{
        opacity: { duration: 0.18 },
        y: reduce ? { duration: 0 } : { type: "spring", stiffness: 120, damping: 14 },
      }}
    >
      {children}
    </motion.div>
  )
}
```

A value bound through `style` is not an animation the provider can switch off, so it branches on the hook too:

```tsx
"use client"
import { useRef } from "react"
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react"

// The frame clips the picture, which is scaled up so that its edges never show while it moves
export function ParallaxImage({ src, alt }: { src: string; alt: string }) {
  const frame = useRef<HTMLDivElement>(null)
  const reduce = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: frame, offset: ["start end", "end start"] })
  const y = useTransform(scrollYProgress, [0, 1], [40, -40])
  return (
    <div ref={frame} className="overflow-hidden">
      <motion.img src={src} alt={alt} style={{ y: reduce ? 0 : y, scale: 1.25 }} />
    </div>
  )
}
```

```css
/* CSS animations and transitions */
@media (prefers-reduced-motion: reduce) {
  .reveal { animation: none; transition: opacity 0.15s; }
}
```

Motion degrades, it does not vanish: the reduced version still shows the change of state (a short fade), without the movement.

## Server rendering

```tsx
// In a client component. In a server component the same JSX works with: import * as motion from "motion/react-client"

// First screen: the server HTML is already in its final state, nothing to wait for
<motion.h1 initial={false} animate={{ opacity: 1 }}>{title}</motion.h1>

// Further down the page: enters once, when scrolled into view
<motion.section
  initial={{ opacity: 0, y: motionTokens.distance.lg }}
  whileInView={{ opacity: 1, y: 0 }}
  viewport={{ once: true }}
  transition={{ duration: motionTokens.duration.slow, ease: motionTokens.easing.smooth }}
/>
```

## Example

```tsx
// components/fade-in-card.tsx
"use client"
import type { ReactNode } from "react"
import { motion } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

export function FadeInCard({ children, delay = 0 }: { children: ReactNode; delay?: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: motionTokens.distance.md }}
      whileInView={{ opacity: 1, y: 0, transition: { ...springs.gentle, delay } }}
      viewport={{ once: true }}
    >
      {children}
    </motion.div>
  )
}
```

The `delay` sits in the transition of the enter target. On the `transition` prop of the component it would also delay every hover and press of the element.

## Mistakes and fixes

| Mistake | Fix |
| --------------------------------------- | ------------------------------- |
| `motion/react` and `framer-motion` imported in one tree | One package, the project's one |
| `initial={{ opacity: 0 }}` on first-screen content | `initial={false}`, or no enter animation |
| No reduced-motion handling | `MotionConfig reducedMotion="user"` at the root, or `useReducedMotion()` in the component |
| `animate={{ width: "100%" }}` | `scaleX`, or the `layout` prop |
| The same `transition={{ duration: 0.4 }}` in many components | A token |
| A Motion hook in a Next.js file without `"use client"` | Add the directive, or move the hook into a client component |
| `window` or `navigator` read while rendering | Read it in an effect |
| A `delay` on the component's `transition` next to `whileHover` | The delay inside the enter target's own `transition` |

## Out of scope

- React Native, Expo and Reanimated: this skill is for the DOM. Loaded there by mistake: say so and go by the project's own stack.
- CSS-only animation and Tailwind `animate-*` classes, beyond the notes above.
- Other animation libraries (GSAP, anime.js), canvas and WebGL.
