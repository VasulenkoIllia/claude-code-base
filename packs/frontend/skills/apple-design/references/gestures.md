# Gestures: drag, flick, sheet, snap

For a control that a finger moves: a bottom sheet, a drawer, a card that is swiped away, a carousel, a slider. The springs and their numbers are in `SKILL.md`, section 3.

## What to take first

- Plain slides: native scrolling with `scroll-snap`, no script.
- A sheet, drawer or carousel component the project already has is used, not rewritten.
- React with Motion: `drag`, `dragConstraints`, `dragElastic` and `onDragEnd` cover tracking, the soft boundary and the speed at release (`frontend:motion`, `references/advanced.md`). What is added here is where to land and with which spring.
- No component in the project: a sheet is a dialog first. `<dialog>` with `showModal()` gives the focus trap, Escape and an inactive page behind; the drag goes on its handle. Everything the gesture does is also possible with a button and the keyboard.

The code below is for the case when nothing of this fits.

## What a gesture may decide

A flick opens or closes a sheet, dismisses a toast, turns a page: things that can be taken back. Deleting, sending, paying and approving are never committed by a flick: the swipe only reveals the action, and it runs on a tap, with the confirmation the project uses.

## Tracking one to one

- The element stays under the finger, at the point where it was grabbed.
- A press on a moving element stops it where it is now, and the drag goes on from that value.
- The drag belongs to the handle or the header of a sheet, not to the whole sheet: its content has to scroll and its buttons have to get their clicks.
- The handle says which direction it takes over, or the browser scrolls the page and cancels the gesture: `touch-action: pan-x` for a vertical drag, `pan-y` for a horizontal one.
- The pointer is captured only when the drag has really begun, about 10 pixels in. Captured on press, it takes the click away from a button inside the handle.
- `pointercancel` means the browser took the gesture over: the element settles without speed.

```ts
const DRAG_START_PX = 10
const SAMPLE_MS = 100
const STILL_MS = 50

type Sample = { y: number; t: number }
type DragHandlers = {
  onGrab: () => number // stops a running spring, returns the value that is on the screen now
  onMove: (value: number) => void
  onRelease: (velocity: number) => void // pixels per second
}

/** Vertical drag by a handle. Returns the function that removes the listeners. */
function trackDrag(handle: HTMLElement, { onGrab, onMove, onRelease }: DragHandlers): () => void {
  const listeners = new AbortController()
  const { signal } = listeners
  let pointer: number | null = null
  let dragging = false
  let startY = 0
  let startValue = 0
  let samples: Sample[] = []

  handle.style.touchAction = "pan-x"

  handle.addEventListener("pointerdown", (e) => {
    if (pointer !== null || e.button !== 0) return // a second finger does not take the drag over
    pointer = e.pointerId
    dragging = false
    startY = e.clientY
    startValue = onGrab()
    samples = []
  }, { signal })

  window.addEventListener("pointermove", (e) => {
    if (e.pointerId !== pointer) return
    if (!dragging) {
      if (Math.abs(e.clientY - startY) < DRAG_START_PX) return
      dragging = true
      startY = e.clientY // the element does not jump by the threshold
      handle.setPointerCapture(e.pointerId)
    }
    samples = [...samples.filter((s) => e.timeStamp - s.t < SAMPLE_MS), { y: e.clientY, t: e.timeStamp }]
    onMove(startValue + e.clientY - startY)
  }, { signal })

  const release = (e: PointerEvent, cancelled: boolean) => {
    if (e.pointerId !== pointer) return
    pointer = null
    // Called after a plain press too: a spring stopped by the press has to settle
    onRelease(dragging && !cancelled ? velocityOf(samples, e.timeStamp) : 0)
  }
  window.addEventListener("pointerup", (e) => release(e, false), { signal })
  window.addEventListener("pointercancel", (e) => release(e, true), { signal })

  return () => listeners.abort()
}

/** A finger that stood still before it was lifted has no speed. */
function velocityOf(samples: Sample[], now: number): number {
  const recent = samples.filter((s) => now - s.t < SAMPLE_MS)
  const first = recent[0]
  const last = recent[recent.length - 1]
  if (!first || !last || last.t === first.t || now - last.t > STILL_MS) return 0
  return ((last.y - first.y) / (last.t - first.t)) * 1000
}
```

In React `trackDrag` is called in an effect, and the function it returns is the cleanup of that effect.

## Landing where the gesture was heading

The snap point is the one nearest to where the element would come to rest, not to where it was released. That is what makes a short flick throw a sheet open. Turning back half way works by itself: the speed points back, and so does the landing.

```ts
const MIN_THROW_PX = 10

/** Distance a flick still travels. 0.998 feels like normal scrolling, 0.99 stops sooner. */
function project(velocity: number, decelerationRate = 0.998): number {
  return ((velocity / 1000) * decelerationRate) / (1 - decelerationRate)
}

function landingPoint(current: number, start: number, velocity: number, snapPoints: number[]): number {
  // A twitch is not a throw: without a real offset the speed does not count
  const landing = Math.abs(current - start) < MIN_THROW_PX ? current : current + project(velocity)
  return snapPoints.reduce((best, p) => (Math.abs(p - landing) < Math.abs(best - landing) ? p : best))
}
```

## Handing the speed over

The animation after the release goes on at the speed of the finger. Motion takes `velocity` in pixels per second, and only a spring set by `visualDuration` or by stiffness and damping uses it (a spring set by `duration` starts from rest). A library that wants a relative speed gets `velocity / (target - current)`; at the target the difference is zero, so skip the animation there.

In a Motion component the thing to animate is its own motion value (`animate(y, target, …)`, with `style={{ y }}`), not the DOM element: the component writes its value over the element at the next render. `dragMomentum={false}` keeps Motion's own inertia out of it. A spring started from a script does not follow `MotionConfig`: with reduced motion the element goes to the target with `{ duration: 0 }`.

## Soft boundary

Past the edge the element follows less and less. A hard stop reads as a frozen app.

```ts
function rubberband(overshoot: number, size: number, constant = 0.55): number {
  return (overshoot * size * constant) / (size + constant * Math.abs(overshoot))
}
```

`size` is the visible size of the area along the axis (for a sheet, the height of the window), not the length of the content. The sign of the overshoot is kept.

## Feel

- **Tap**: highlighted on press, done on release. Moving the finger away cancels it, moving back restores it.
- **Several possible gestures** are followed from the first move, and the losers are dropped once the intent is clear. An event that only reports a finished swipe comes too late for feedback.
- **Double tap** delays every single tap: add it only where it is really needed.
- **Smoothness**: move by `transform` and `opacity` only. `will-change` is added after dropped frames were measured, not in advance.

## Check on a phone

Grab the sheet while it is still moving. Flick it up and down quickly. Drag it past the edge. Turn it back half way. Scroll the content inside it to the end. Press the buttons in its header. If any of these jumps, sticks or does nothing, it is not done; what could not be tried on a real phone is named as not checked.
