# Motion patterns

Patterns for the common UI animations, built on the tokens and springs of `SKILL.md` (imported here as `@/lib/motion-tokens`: use the project's own path). Which of them a page gets is a design decision: a pattern says how, not whether. The imports are written for `motion/react`; a project on `framer-motion` takes them from `framer-motion`. The class names are Tailwind. No tokens module in the project: the numbers stay next to the component (`SKILL.md`, «Before writing code»).

## Rules

1. An exit animation plays when four things hold: the conditional render sits inside `AnimatePresence`; `AnimatePresence` itself stays mounted (it is not inside the condition and does not unmount together with its child); its direct child has a stable `key`; the element has an `exit` prop. Miss one and the element just disappears, with no warning.
2. Inside `AnimatePresence`, enter and exit are written together: `initial`, `animate`, `exit`. An element that never leaves needs no `exit`.
3. A content swap in one place uses `mode="wait"`: the new content enters after the old one has left.
4. `layout` measures every element that carries it: fine on a few elements, heavy on every row of a long list (animate only the rows that change, or virtualize). A child of a `layout` element gets `layout` or `layout="position"` too, or it is stretched while the parent changes size.
5. `mode="popLayout"` takes the leaving element out of the flow, so the siblings that carry `layout` close the gap at once. The parent needs a `position` other than `static`, and a direct child that is a component of your own forwards its `ref` to the DOM element.
6. A stagger step of about 0.05-0.10 s, and a whole stagger of about half a second: with many items lower the step or stagger only the first ones.
7. A dialog needs a focus trap, the return of focus to what opened it, close on Escape, a scroll lock, a name and the dialog role. The dialog primitive the project already has gives them, and the animation goes onto its parts (below). A hand-made modal is not a pattern of this file; a new dependency for it is the owner's decision.
8. A scroll reveal plays once: `viewport={{ once: true }}`.

## Choosing the pattern

| Situation | Pattern |
| ---------------------------------------- | ---------------------- |
| Element appears / disappears             | `AnimatePresence`      |
| List of items loading in sequence        | Stagger variants       |
| One piece of content replaces another    | `AnimatePresence mode="wait"` |
| Navigating between routes                | Page transition        |
| Element changes size in place            | `layout` prop          |
| Same element moves between two places of one tree | `layoutId`    |
| Element enters when scrolled into view   | `whileInView`          |
| Value tied to scroll position            | `useScroll` + `useTransform` |

### `mode` of `AnimatePresence`

| Mode | Use when |
| ------- | --------------------------------------- |
| `wait` | Content swaps, one at a time |
| `sync` | Stacked notifications (overlap is fine) |
| `popLayout` | An item leaves a list and the rest reflow (rule 5) |

### `layout` and `layoutId`

- `layout` animates the element's own change of size or position, in place.
- `layoutId` links two separate elements and moves one into the other. Both live in the same React tree during the change: it does not carry an element from one Next.js route to the next.

## Button feedback

```tsx
"use client"
import { motion } from "motion/react"
import type { HTMLMotionProps } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

export function PressButton(props: HTMLMotionProps<"button">) {
  return (
    <motion.button
      type="button"
      whileHover={{ scale: motionTokens.scale.pop }}
      whileTap={{ scale: motionTokens.scale.press }}
      transition={springs.snappy}
      {...props}
    />
  )
}
```

## Stagger list

```tsx
"use client"
import { motion } from "motion/react"
import type { Variants } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

const container: Variants = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.08, delayChildren: 0.1 } },
}

const row: Variants = {
  hidden:  { opacity: 0, y: motionTokens.distance.md },
  visible: { opacity: 1, y: 0, transition: springs.gentle },
}

export function StaggerList({ items }: { items: { id: string; label: string }[] }) {
  return (
    <motion.ul variants={container} initial="hidden" animate="visible">
      {items.map((item) => (
        <motion.li key={item.id} variants={row}>
          {item.label}
        </motion.li>
      ))}
    </motion.ul>
  )
}
```

## Content swap

```tsx
"use client"
import type { ReactNode } from "react"
import { AnimatePresence, motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

// swapKey changes when the content does: the old content fades out, then the new one fades in
export function Swap({ swapKey, children }: { swapKey: string; children: ReactNode }) {
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.span
        key={swapKey}
        className="inline-block"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={{ duration: motionTokens.duration.fast }}
      >
        {children}
      </motion.span>
    </AnimatePresence>
  )
}
```

A `span`, so that it can sit inside a button or a heading. The wait costs one `fast` duration before the new content shows: not for feedback that has to be instant.

## Dialog

The primitive keeps the focus trap, the return of focus, Escape, the scroll lock and the roles; Motion gets the unmount. With Radix Dialog that is `forceMount` on the parts, `asChild` onto the motion elements, and `AnimatePresence` around the portal. Another primitive has its own way to leave the unmount to the animation: read its docs before copying this.

This is for a project that already has Radix Dialog: take the import from the package the project uses (`radix-ui`, `@radix-ui/react-dialog`, or the parts of its own `ui/dialog` wrapper). A project with no dialog primitive: do not add one for the sake of the animation, name the gap to the owner.

```tsx
"use client"
import { useState } from "react"
import type { ReactNode } from "react"
import { Dialog } from "radix-ui"
import { AnimatePresence, motion } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

const leave = { duration: motionTokens.duration.fast }

// trigger: one element that takes a ref, a <button> for one. The trigger sits inside the Root:
// that is how Radix knows where to return the focus when the dialog closes.
export function AnimatedDialog({ trigger, title, children }: {
  trigger: ReactNode
  title: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>
      <AnimatePresence>
        {open && (
          <Dialog.Portal key="dialog" forceMount>
            <Dialog.Overlay asChild forceMount>
              <motion.div
                className="fixed inset-0 grid place-items-center bg-black/50 p-4"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0, transition: leave }}
              >
                <Dialog.Content asChild forceMount>
                  <motion.div
                    className="max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-y-auto rounded-xl bg-white p-6"
                    initial={{ opacity: 0, scale: motionTokens.scale.press, y: motionTokens.distance.sm }}
                    animate={{ opacity: 1, scale: 1, y: 0, transition: springs.gentle }}
                    exit={{ opacity: 0, scale: motionTokens.scale.press, y: motionTokens.distance.sm, transition: leave }}
                  >
                    <Dialog.Title>{title}</Dialog.Title>
                    {children}
                  </motion.div>
                </Dialog.Content>
              </motion.div>
            </Dialog.Overlay>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  )
}
```

The overlay and the panel leave in the same short time: an overlay that is already invisible while the panel still springs out would keep taking the clicks. A dialog that is opened from elsewhere (a controlled `open`) returns the focus itself, in `onCloseAutoFocus` of the content.

The panel is centered by the grid of the overlay, not by a transform of its own: Motion writes the `transform` of the element it animates, and a CSS `transform` on the same element (a `translate-*` class of Tailwind 3, for one) is replaced.

## Toast stack

The live region is in the page before the first toast: a region that arrives together with its text is often not announced. `aria-atomic="false"` makes it read only the new toast, not the whole stack again.

```tsx
"use client"
import { AnimatePresence, motion } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

export function ToastStack({ toasts }: { toasts: { id: string; text: string }[] }) {
  return (
    <div role="status" aria-live="polite" aria-atomic="false" className="fixed bottom-4 right-4 flex flex-col gap-2">
      <AnimatePresence mode="sync">
        {toasts.map((toast) => (
          <motion.div
            key={toast.id}
            layout
            initial={{ opacity: 0, x: motionTokens.distance.xl, scale: motionTokens.scale.subtle }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: motionTokens.distance.xl, scale: motionTokens.scale.subtle }}
            transition={springs.snappy}
          >
            {toast.text}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
```

An error goes to its own `role="alert"` region. A toast that leaves by itself has a close button and waits while it is hovered or focused.

## Page transition

Next.js App Router: a `template.tsx` is mounted anew when the segment right below it changes (a dynamic param too), so its enter animation plays for each such page. A root `app/template.tsx` does not remount between pages deeper in one segment (`/blog/a` to `/blog/b`): the template goes to the level whose child changes. The first page of a visit skips the enter: its HTML comes from the server already visible. The router removes the old page at once, so this gives no exit half; do not promise an exit transition between routes without checking it in the project's Next.js version. Templates on several levels import one flag from one module, a copy in each file would skip the first enter of each; where a `loading.tsx` shows first, the enter plays on it and not on the page.

```tsx
// app/template.tsx
"use client"
import { useEffect } from "react"
import type { ReactNode } from "react"
import { motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

// True until the first page of this visit has mounted; on the server it never changes.
let isFirstPage = true

export default function Template({ children }: { children: ReactNode }) {
  const skipEnter = isFirstPage
  useEffect(() => {
    isFirstPage = false
  }, [])

  return (
    <motion.div
      initial={skipEnter ? false : { opacity: 0, y: motionTokens.distance.sm }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: motionTokens.duration.normal, ease: motionTokens.easing.smooth }}
    >
      {children}
    </motion.div>
  )
}
```

React Router in a Vite app, declarative mode (`BrowserRouter` with `Routes`): the old route has to stay rendered while it leaves, so `Routes` gets the location that `AnimatePresence` is keyed by. The data router (`createBrowserRouter` with `RouterProvider`) renders through `Outlet` and is not covered by this example.

```tsx
import type { ReactNode } from "react"
import { AnimatePresence, motion } from "motion/react"
import { Routes, useLocation } from "react-router" // "react-router-dom" where the project imports from it
import { motionTokens } from "@/lib/motion-tokens"

// children: the <Route> elements of the app
export function AnimatedRoutes({ children }: { children: ReactNode }) {
  const location = useLocation()
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={location.pathname}
        initial={{ opacity: 0, y: motionTokens.distance.sm }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -motionTokens.distance.sm }}
        transition={{ duration: motionTokens.duration.fast, ease: motionTokens.easing.smooth }}
      >
        <Routes location={location}>{children}</Routes>
      </motion.div>
    </AnimatePresence>
  )
}
```

## Scroll reveal

```tsx
"use client"
import type { ReactNode } from "react"
import { motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function Reveal({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: motionTokens.distance.lg }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: motionTokens.duration.slow, ease: motionTokens.easing.smooth }}
    >
      {children}
    </motion.div>
  )
}
```

## Scroll progress bar

```tsx
"use client"
import { motion, useScroll } from "motion/react"

export function ScrollProgress() {
  const { scrollYProgress } = useScroll()
  return (
    <motion.div
      aria-hidden="true"
      className="fixed left-0 top-0 h-1 w-full origin-left bg-indigo-500"
      style={{ scaleX: scrollYProgress }}
    />
  )
}
```

A progress bar follows the scroll under reduced motion too: it shows a state and does not decorate.

## Expanding card

```tsx
"use client"
import { useState } from "react"
import { AnimatePresence, motion } from "motion/react"
import { motionTokens } from "@/lib/motion-tokens"

export function ExpandingCard({ title, body }: { title: string; body: string }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <motion.div layout>
      <motion.h2 layout="position" className="font-semibold">
        <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {title}
        </button>
      </motion.h2>

      <AnimatePresence>
        {expanded && (
          <motion.p
            key="body"
            layout="position"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: motionTokens.duration.fast }}
          >
            {body}
          </motion.p>
        )}
      </AnimatePresence>
    </motion.div>
  )
}
```

## Shared element

```tsx
"use client"
import { motion } from "motion/react"

// The same layoutId in the list and in the detail view of one tree: Motion moves one into the other.
// object-cover keeps the picture from stretching while the box changes its proportions.
export function Thumb({ id, src, alt }: { id: string; src: string; alt: string }) {
  return <motion.img layoutId={`image-${id}`} src={src} alt={alt} className="h-16 w-16 rounded object-cover" />
}

export function Hero({ id, src, alt }: { id: string; src: string; alt: string }) {
  return <motion.img layoutId={`image-${id}`} src={src} alt={alt} className="aspect-video w-full rounded-xl object-cover" />
}
```

## A list with enter, exit and reflow

```tsx
"use client"
import { AnimatePresence, motion } from "motion/react"
import { motionTokens, springs } from "@/lib/motion-tokens"

export function AnimatedList({ items, onRemove, removeLabel }: {
  items: { id: string; label: string }[]
  onRemove: (id: string) => void
  removeLabel: (label: string) => string
}) {
  return (
    <ul className="relative space-y-2">
      {/* initial={false}: the items present at the first render do not animate in */}
      <AnimatePresence mode="popLayout" initial={false}>
        {items.map((item) => (
          <motion.li
            key={item.id}
            layout
            initial={{ opacity: 0, y: motionTokens.distance.sm }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, scale: motionTokens.scale.subtle }}
            transition={springs.gentle}
            className="flex items-center justify-between rounded-lg bg-white p-3 shadow-sm"
          >
            <span>{item.label}</span>
            <button type="button" aria-label={removeLabel(item.label)} onClick={() => onRemove(item.id)}>
              ×
            </button>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  )
}
```

After a removal the focus was on a button that is gone: move it to the next row or to the list.

## Mistakes and fixes

| Mistake | Fix |
| -------------------------------------------- | ------------------------------------------ |
| `{open && <AnimatePresence>…}` | `AnimatePresence` outside the condition |
| `AnimatePresence` child without a `key` | A stable `key` on the direct child |
| No `exit` on an element that leaves | `initial`, `animate` and `exit` together |
| A content swap where old and new overlap | `mode="wait"` |
| `layout` on every row of a 50-item list | Only on the rows that change, or virtualize |
| `mode="popLayout"` and the leaving item lands in the wrong place | A positioned parent (`relative`) |
| `staggerChildren: 0.2` on a 10-item list | About 0.05-0.10, half a second in total |
| A hand-made modal | The project's dialog primitive |
| `whileInView` that replays on every scroll | `viewport={{ once: true }}` |
| A CSS `transform` and Motion's `x`/`y` on one element | Position with the parent's layout, animate the child |
