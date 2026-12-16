---
name: apple-design
description: "Вебінтерфейс у стилі Apple чи iOS: матове скло, напівпрозорі панелі, глибина, пружинний рух, системна типографіка. Use when a web UI should look or feel like Apple, iOS or macOS, when adding frosted glass or translucent bars, or when a bottom sheet has to follow the finger and settle the way it does on an iPhone. Not for an ordinary enter, hover or list animation, not for a page that only breaks on a phone, and not for React Native."
license: MIT
---

# Apple-style interfaces on the web

How to give a web interface the feel of Apple's own: instant response, motion that can be caught and turned around, translucent layers that show depth, type that changes with its size. The ideas come from Apple's public design talks (first of all "Designing Fluid Interfaces", WWDC 2018), carried over to CSS, Pointer Events and spring libraries.

The through-line: an interface feels alive when motion starts from what is on the screen now, takes over the speed of the finger, goes where the gesture was heading, and can be grabbed and reversed at any moment.

## Where this applies

- The task asks for the look or the feel of Apple, iOS or macOS. Without that request the direction of a design belongs to `frontend:frontend-design`, and an ordinary enter, hover or list animation to `frontend:motion`.
- The rules of the project and of the owner win. A design system, a mockup or motion tokens the project already has replace the numbers below. A change request or a bug fix is no reason to restyle the rest of the page.
- A style, not a copy: no Apple logo, no product screenshots, no screen rebuilt from an Apple app. The San Francisco font files and SF Symbols are licensed for work on Apple's platforms, so a web app does not ship them: `system-ui` already gives San Francisco on an Apple device, and the icons come from the project's own set.
- How to build the motion in React (imports, tokens, `MotionConfig`, server rendering) is in `frontend:motion`. How the page behaves on a phone (safe areas, `touch-action`, tap highlight, viewport height) is in `frontend:mobile-native`.
- Reference files, read the one the task needs:
  - `references/gestures.md`: drag, swipe, bottom sheet, momentum, snapping, soft boundaries, with code.
  - `references/principles.md`: Apple's design principles, kinds of feedback, wayfinding, prototyping. For the design of a whole screen or flow.

## 1. Response

Lag breaks the feeling of touching the thing itself, so this comes first.

- Respond on press, not on release: the button changes the moment it is pressed. That is the picture only: the action (pay, send, delete) still runs on `click`.
- Look for delay a person feels: waiting for a transition to finish, a timer before the visual answer, the double-tap delay. A debounce, a rate limit or a guard against a double submit that protects the server or money stays: the picture answers at once, the action goes once.
- During a drag, a slider or a sheet the interface follows the pointer the whole way, not only at the end.

```css
.button {
  transition: transform 100ms ease-out;
}
.button:active {
  transform: scale(0.97);
}
```

## 2. Motion that can be interrupted

The most important rule of the set. A person can grab a moving element and turn it back without waiting for the animation to end.

- Input is never locked because something moves. A button whose request is on the way is disabled until the answer.
- A new animation starts from the value on the screen, not from the target of the old one; otherwise the element jumps.
- What a finger drives is animated by a spring, not by `@keyframes`: keyframes cannot be caught half way.
- When a gesture reverses, its speed is carried over. Cutting one animation and starting another from zero speed feels like hitting a wall.
- Two-dimensional motion is two springs, X and Y: their speeds differ.

## 3. Springs

A fixed-duration animation cannot answer new input; a spring can, because new input only moves its target. Apple describes a spring by two numbers:

- **Damping ratio**: how much it overshoots. `1.0` settles without a bounce, below that it bounces.
- **Response**: how fast it gets to the target, in seconds. This is not a duration: the time to settle follows from the two numbers.

Starting values:

| Interaction | Damping ratio | Response |
| --- | --- | --- |
| Most of the interface | `1.0` | `0.3` to `0.4` |
| Moving or repositioning an element | `1.0` | `0.4` |
| Rotation | `0.8` | `0.4` |
| Sheet or drawer opened by a tap or a key | `1.0` | `0.3` |
| Sheet or drawer settling after a flick | `0.8` | `0.3` |

Bounce only where the gesture itself had speed: a flick, a throw, a released drag. A menu that simply opens does not bounce.

In Motion the close equivalents are `bounce` (about one minus the damping ratio) and `visualDuration` (close to the response). Motion's own `damping` is a physical coefficient, not this ratio.

```ts
import { animate } from "motion/react"

// y is the motion value of the component: const y = useMotionValue(0), style={{ y }}

// Default: no overshoot
animate(y, 0, { type: "spring", bounce: 0, visualDuration: 0.35 })

// After a flick: a little bounce, and the speed of the finger goes on
animate(y, target, { type: "spring", bounce: 0.2, visualDuration: 0.3, velocity })
```

`visualDuration`, not `duration`: a Motion spring set by `duration` starts from rest and ignores `velocity`, so the seam between the drag and the animation shows.

## 4. Where things come from and go

- An element leaves the way it came: a panel that slid in from the right goes back to the right.
- A menu, a popover or a sheet grows out of the control that opened it: `transform-origin` at the trigger.
- Frames in the middle of a motion already point at its end: a control that expands grows towards where it will be.

## 5. Materials and depth

Translucent layers float above the content and show what is above what.

- Navigation, toolbars and sheets are translucent layers with the content scrolling beneath, not opaque strips.
- Heavier material separates large regions (a sidebar), lighter material draws the eye to controls. A light translucent layer never lies on another light one: the text stops being readable.
- A larger surface looks thicker: more blur and a deeper shadow than a small chip.
- A modal task dims the page behind it. A panel that does not block the work has no scrim. In a stack of sheets each lower one is dimmed and pushed back.
- Text over a translucent layer is darker or lighter than usual and a little heavier; grey text on glass disappears. Colour goes on a solid element, not on the glass.
- Instead of a line under a sticky header, the content fades where it goes under it, and only when something is under it.
- Glass appears by scale and opacity together, with the blur fixed: animating the radius of the blur repaints the surface on every frame.

```css
.toolbar {
  --toolbar-tint: 255 255 255;
  --toolbar-line: rgb(0 0 0 / 0.08);
  background: rgb(var(--toolbar-tint) / 0.92); /* no blur support: almost solid */
  border-bottom: 1px solid var(--toolbar-line);
}
@media (prefers-color-scheme: dark) {
  .toolbar {
    --toolbar-tint: 28 28 30;
    --toolbar-line: rgb(255 255 255 / 0.12);
  }
}
@supports (backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px)) {
  .toolbar {
    background: rgb(var(--toolbar-tint) / 0.72);
    -webkit-backdrop-filter: blur(20px) saturate(180%); /* Safari before 18 */
    backdrop-filter: blur(20px) saturate(180%);
  }
}
```

The theme changes only the two variables: a project that switches it by a class sets them under that class, and a project with its own surface tokens takes those. The thin line is the simple form, the fade is the finer one. Blur costs frames: use it on the few layers that float, never on every row of a list, and look at it on an older phone. Contrast of the text is checked over the worst content that can scroll beneath.

## 6. Typography

- Letter spacing depends on the size. Large headings are tighter (about `-0.02em`), body text stays near zero, the smallest text is slightly looser. One value for everything is wrong somewhere.
- Line height goes the other way: tight on large headings, looser in body text.
- Hierarchy is weight, size and line height together, not size alone.
- The system font is the right default here: the request for an Apple look is the reason to choose it. A brand font of the project wins over it.
- The text follows the reader's size setting: spacing in `rem` or `em`, so a larger font does not break the layout.

```css
:root { font: 100%/1.5 system-ui, sans-serif; }

.display {
  font-size: clamp(2rem, 5vw, 4rem);
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-optical-sizing: auto;
}
```

## 7. Sound and vibration

Feedback for another sense is added at the moment that caused it (the switch flips, the item snaps home), on the same frame as the picture, and only where it means something: a success, an error, a commit. On the web this is an extra, never the only signal: Safari has no Vibration API, so a web app on an iPhone does not vibrate.

A success is shown, heard or felt only after the server confirmed it. Until then the screen says that the action is on its way: the answer to a press is not a receipt.

## 8. Reduced motion, transparency, contrast

Less motion does not mean no feedback: a short fade in place of a slide.

```css
/* After the rules of the toolbar above: the specificity is the same, so the order decides */
@media (prefers-reduced-motion: reduce) {
  .button:active { transform: none; opacity: 0.7; }
}
@media (prefers-reduced-transparency: reduce) {
  .toolbar { background: rgb(var(--toolbar-tint)); -webkit-backdrop-filter: none; backdrop-filter: none; }
}
@media (prefers-contrast: more) {
  .toolbar { background: rgb(var(--toolbar-tint)); border-bottom-color: currentColor; }
}
```

- A spring started from a script branches by itself: with `useReducedMotion()` the movement gets `{ duration: 0 }` and no bounce, a short fade may stay (`frontend:motion`, rule 3).
- A sheet or a drawer that is hidden by `transform` keeps its transform: with reduced motion only its transition goes, or the closed sheet appears on the screen.
- Safari does not report `prefers-reduced-transparency`, so on an iPhone this block never runs. The glass has to be readable without it.
- No page-wide moving backgrounds, no slow endless swinging, no abrupt jump between a dark and a light screen.

## Before you finish

| Check | Right |
| --- | --- |
| Press feedback | on press, about 100 ms |
| Spring by default | no bounce, response 0.3 to 0.4 |
| Bounce | only after a gesture with speed |
| Catching a moving element | works, with no jump |
| Enter and exit | the same path |
| Text on glass | readable over any content, dark theme too |
| Headings | tighter letters and lines than the body text |
| Reduced motion | a fade, springs from scripts too, and closed sheets stay closed |
| A success | only after the server answered |
| Fonts and icons | no Apple font files, no SF Symbols in the bundle |

---

Derived from the skill `apple-design` of emilkowalski/skills (MIT) and changed for this library.
