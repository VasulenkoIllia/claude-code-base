# Motion: drag, text, SVG, scroll, sequences

Interactive and imperative patterns, for when `patterns.md` is not enough. They use the tokens and springs of `SKILL.md` (imported here as `@/lib/motion-tokens`: use the project's own path). No tokens module in the project: the numbers stay next to the component (`SKILL.md`, «Before writing code»). The imports are written for `motion/react`; a project on `framer-motion` takes them from `framer-motion`. The class names are Tailwind.

## Rules

1. A gesture is never the only way to do an action: what a drag, a swipe or a long press does, a button or a key does too.
2. Drag and swipe are checked with touch, not only with the mouse: the thresholds feel different under a finger, and a drag surface takes the scroll away from the finger on it.
3. A swipe has explicit thresholds: a long enough offset, or a fast enough move in the direction of that offset.
4. A loader that loops forever is CSS (keyframes, the `animate-spin` and `animate-pulse` classes of Tailwind), not a JavaScript loop. An imperative animation is stopped in the cleanup of its effect.
5. `animate()` of `useAnimate` is called from an effect or an event handler, when the `scope` ref is already on an element.
6. Motion values come from hooks (`useMotionValue`, `useSpring`, `useTransform`); none is constructed in the render body.
7. Every listener added in an effect is removed in its cleanup.
8. An SVG morph needs two paths with the same commands in the same order; otherwise the shape snaps instead of flowing.
9. Reduced motion: in Motion 14 the `animate` of `useAnimate` follows the root `MotionConfig` (no transform and size animation, opacity stays); on an older version check it. The standalone `animate()` and a value bound through `style` do not follow it: those branch on `useReducedMotion()`, and so does everything in a project without the provider.

## Choosing the API

| Scenario | API |
| ------------------------------ | -------------------------------- |
| Free drag inside bounds | `drag` + `dragConstraints`, the release tuned by `dragTransition` |
| Ordered drag-to-reorder list | `Reorder.Group` + `Reorder.Item`, a handle through `useDragControls` |
| Swipe to dismiss | `drag="x"` + offset and velocity in `onDragEnd` |
| Value smoothed over time | `useSpring` |
| Value derived from another | `useTransform` |
| Multi-step sequence | `useAnimate`: one call with a stagger, or `await` between steps |
| A number that changes | A motion value driven by `animate()` |
| Text entering word by word | Stagger on `inline-block` spans |
| SVG drawing on | `pathLength` 0 → 1 |
| Circular progress | `strokeDashoffset` |

### `useSpring` or a spring transition

| | `useSpring` | `transition: springs.*` |
| -------------- | ---------------------------------------- | ----------------------- |
| Use for | Values that follow the pointer or the scroll | Discrete changes of state |
| Updates | Continuous, every frame | Started by a change of state |

### Motion values

`useMotionValue` and `useTransform` compute on every frame without a React render; `useSpring` smooths a value that jumps:

```tsx
const x = useMotionValue(0)
const opacity = useTransform(x, [-200, 0, 200], [0, 1, 0])
// opacity follows x: no setState, no re-render

const { scrollYProgress } = useScroll()
const smoothProgress = useSpring(scrollYProgress, { stiffness: 120, damping: 20 })
```

## Draggable card

`dragTransition` takes the options of the release (inertia), not a spring preset.

```tsx
"use client"
import type { ReactNode } from "react"
import { motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function DraggableCard({ children }: { children: ReactNode }) {
  return (
    <motion.div
      drag
      dragConstraints={{ left: -100, right: 100, top: -100, bottom: 100 }}
      dragElastic={0.1}
      dragTransition={{ bounceStiffness: 300, bounceDamping: 20 }}
      whileDrag={{ scale: motionTokens.scale.pop, boxShadow: "0 16px 40px rgba(0,0,0,0.2)" }}
    >
      {children}
    </motion.div>
  )
}
```

## Swipe to dismiss

The card returns to its place unless the swipe passes a threshold; the button does the same for the keyboard. `drag="x"` leaves vertical scrolling to the page. The exit continues the swipe: without a direction the card would slide back to its place while it fades.

```tsx
"use client"
import type { ReactNode } from "react"
import { motion } from "motion/react"
import type { Variants } from "motion/react"

const OFFSET_THRESHOLD = 80
const VELOCITY_THRESHOLD = 500

// A card that is being removed gets no new props, so the direction reaches its exit through
// the presence. At the call site, each card with a key:
//   <AnimatePresence custom={direction}>
//     <DismissibleCard key={id} onDismiss={(to) => { setDirection(to); remove(id) }} ... />
const flyOff: Variants = {
  exit: (direction: 1 | -1 = 1) => ({ opacity: 0, x: direction * 240 }),
}

export function DismissibleCard({ children, onDismiss, dismissLabel }: {
  children: ReactNode
  onDismiss: (direction: 1 | -1) => void
  dismissLabel: string
}) {
  return (
    <motion.div
      drag="x"
      dragSnapToOrigin
      onDragEnd={(_, info) => {
        const far = Math.abs(info.offset.x) > OFFSET_THRESHOLD
        const flick =
          Math.abs(info.velocity.x) > VELOCITY_THRESHOLD &&
          Math.sign(info.velocity.x) === Math.sign(info.offset.x)
        if (far || flick) onDismiss(info.offset.x < 0 ? -1 : 1)
      }}
      variants={flyOff}
      exit="exit"
    >
      {children}
      <button type="button" onClick={() => onDismiss(1)}>
        {dismissLabel}
      </button>
    </motion.div>
  )
}
```

A sheet or a drawer that closes on drag is a dialog first: take the project's primitive for it, the animation as in `patterns.md`, the drag on its content.

## Reorderable list

The handle is the only drag surface, so a finger on the row still scrolls the page. In Motion 14 a `Reorder.Item` takes the focus and moves by keys: Space grabs it, the arrows move it, Escape puts it back. Check it in the project's version and say on the page how it works; on a version without it the rows get buttons that move a row up and down.

```tsx
"use client"
import { useState } from "react"
import { Reorder, useDragControls } from "motion/react"

type Item = { id: string; label: string }

function SortableRow({ item }: { item: Item }) {
  const controls = useDragControls()
  return (
    <Reorder.Item value={item} dragListener={false} dragControls={controls} className="flex items-center gap-2">
      <span
        aria-hidden="true"
        className="cursor-grab select-none px-1"
        style={{ touchAction: "none" }}
        onPointerDown={(event) => controls.start(event)}
      >
        ::
      </span>
      {item.label}
    </Reorder.Item>
  )
}

export function SortableList({ initialItems }: { initialItems: Item[] }) {
  const [items, setItems] = useState(initialItems)
  return (
    <Reorder.Group axis="y" values={items} onReorder={setItems}>
      {items.map((item) => (
        <SortableRow key={item.id} item={item} />
      ))}
    </Reorder.Group>
  )
}
```

## Word-by-word reveal

The real text stays in one piece for assistive technology; the animated copy is hidden from it. The component is a `span`, so that it sits inside the element the text belongs to: `<h1><AnimatedText text={title} /></h1>`.

```tsx
"use client"
import { motion } from "motion/react"
import type { Variants } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

const line: Variants = { hidden: {}, visible: { transition: { staggerChildren: 0.05 } } }
const word: Variants = {
  hidden:  { opacity: 0, y: motionTokens.distance.md },
  visible: { opacity: 1, y: 0, transition: springs.gentle },
}

export function AnimatedText({ text }: { text: string }) {
  return (
    <span>
      <span className="sr-only">{text}</span>
      <motion.span aria-hidden="true" variants={line} initial="hidden" animate="visible">
        {text.split(" ").map((part, index) => (
          <motion.span key={index} className="mr-1 inline-block" variants={word}>
            {part}
          </motion.span>
        ))}
      </motion.span>
    </span>
  )
}
```

This is mostly asked for on a heading of the first screen, where rule 4 of `SKILL.md` applies: the visible words wait for the script. Keep it to a short line (rule 6 of `patterns.md`: half a second in total).

## A number that changes

The markup holds the real value, so the server HTML is right; the number runs only when the value changes later. A count-up from zero on the first view hides the real number until it ends.

```tsx
"use client"
import { useEffect } from "react"
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function AnimatedNumber({ value }: { value: number }) {
  const reduce = useReducedMotion()
  const current = useMotionValue(value)
  const rounded = useTransform(current, (latest) => Math.round(latest))

  useEffect(() => {
    if (reduce) {
      current.set(value)
      return
    }
    const controls = animate(current, value, {
      duration: motionTokens.duration.slow,
      ease: motionTokens.easing.smooth,
    })
    return () => controls.stop()
  }, [current, reduce, value])

  return <motion.span>{rounded}</motion.span>
}
```

## SVG path draw-on

```tsx
"use client"
import { motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function DrawnCurve() {
  return (
    <svg width="100" height="100" viewBox="0 0 100 100" aria-hidden="true">
      <motion.path
        d="M 0 100 Q 50 0 100 100"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        initial={{ pathLength: 0, opacity: 0 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: motionTokens.duration.slow, ease: motionTokens.easing.smooth }}
      />
    </svg>
  )
}
```

## Progress ring

```tsx
"use client"
import { motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

const RADIUS = 40
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

export function ProgressRing({ progress, label }: { progress: number; label: string }) {
  const value = Math.min(100, Math.max(0, progress))
  return (
    <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value)}>
      <svg width="100" height="100" viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r={RADIUS} fill="none" stroke="#e5e7eb" strokeWidth="8" />
        <motion.circle
          cx="50" cy="50" r={RADIUS}
          fill="none" stroke="#6366f1" strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          initial={false}
          animate={{ strokeDashoffset: CIRCUMFERENCE - (value / 100) * CIRCUMFERENCE }}
          transition={{ duration: motionTokens.duration.normal, ease: motionTokens.easing.smooth }}
          style={{ rotate: -90, transformOrigin: "center" }}
        />
      </svg>
    </div>
  )
}
```

## Scroll-linked movement

Only the position follows the scroll: the content is readable in the server HTML and without the script.

```tsx
"use client"
import { useRef } from "react"
import type { ReactNode } from "react"
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function ScrollLinkedSection({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLElement>(null)
  const reduce = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] })
  const y = useTransform(scrollYProgress, [0, 0.3], [motionTokens.distance.lg, 0])
  return (
    <motion.section ref={ref} style={{ y: reduce ? 0 : y }}>
      {children}
    </motion.section>
  )
}
```

## A sequence with `useAnimate`

A selector passed to `animate` is scoped to the element that holds `scope`. The keyframes carry the start state, so the list is in the server HTML as it should end up and shows for a moment before the effect runs; hide it in CSS only when the content is not needed without JavaScript.

```tsx
"use client"
import { useEffect } from "react"
import type { ReactNode } from "react"
import { stagger, useAnimate, useReducedMotion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function Steps({ children }: { children: ReactNode }) {
  const [scope, animate] = useAnimate<HTMLOListElement>()
  const reduce = useReducedMotion()

  useEffect(() => {
    if (reduce) return
    const controls = animate(
      "li",
      { opacity: [0, 1], x: [motionTokens.distance.md, 0] },
      { duration: motionTokens.duration.normal, delay: stagger(0.08) },
    )
    return () => controls.stop()
  }, [animate, reduce])

  return <ol ref={scope}>{children}</ol>
}
```

Steps that wait for each other, in an event handler of the same component:

```tsx
async function confirm() {
  await animate(".icon", { scale: [1, 1.2, 1] }, { duration: motionTokens.duration.fast })
  await animate(".label", { opacity: [0, 1] }, { duration: motionTokens.duration.fast })
}
```

## Loaders

A spinner or a pulse that runs until the data arrives is CSS: it costs no script. The text is there for assistive technology and for reduced motion, where the spinner stands still:

```html
<span class="inline-flex items-center gap-2">
  <span aria-hidden="true" class="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none"></span>
  <span class="sr-only">Loading</span> <!-- the project's string -->
</span>

<div aria-hidden="true" class="h-4 w-3/4 animate-pulse rounded bg-gray-200 motion-reduce:animate-none"></div>
```

A loader that should be announced when it appears goes into a live region that is already in the page (`role="status"` on a container that was rendered before the loader), not into a new one that arrives together with it.

The label of a button that goes into a loading state is a content swap (`patterns.md`); the button keeps its width, and whether it is disabled meanwhile is the project's rule.

## Mistakes and fixes

| Mistake | Fix |
| ---------------------------------------------- | ------------------------------------------------ |
| An action only a gesture can do | A button or a key for the same action |
| A card that slides back while its exit fades | The direction of the swipe in the exit, through `AnimatePresence custom` |
| Drag checked only with the mouse | Check with touch too |
| A whole row as the drag surface of a long list | A handle with `useDragControls` |
| A JavaScript loop for a spinner | CSS animation |
| A swipe judged by velocity alone | Offset, or velocity in the direction of the offset |
| `animate()` called while rendering | Call it in an effect or a handler |
| A motion value constructed in the render body | `useMotionValue` |
| An effect with a listener and no cleanup | Remove the listener, stop the controls |
| A spring preset passed to `dragTransition` | Its own options: `bounceStiffness`, `bounceDamping`, `power`, `timeConstant` |
| An SVG morph between paths with different commands | Bring the paths to the same commands first |
| `aria-hidden` on animated text with no readable copy | The text once for assistive technology, the animated copy hidden |

## Out of scope

- Sheets and drawers as components (the project's dialog primitive), long press.
- Drag and drop between containers with its own state (dnd-kit and the like).
- Canvas and WebGL animation, game loops.
