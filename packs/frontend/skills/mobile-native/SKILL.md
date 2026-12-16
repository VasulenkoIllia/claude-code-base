---
name: mobile-native
description: "Вебзастосунок на телефоні, що поводиться як встановлений додаток (PWA): висота екрана, виріз і safe area, клавіатура, зум полів, тап, скрол, статус-бар. Use when a web app is built for phones or the home screen, or when it is fine on a laptop but wrong on a phone: content under the notch, a hidden bottom bar, zoom into an input, hover stuck after a tap, pull-to-refresh. Not for React Native or Expo."
license: MIT
---

# A web app that feels installed on a phone

The small CSS and meta-tag fixes that separate a site in a browser from something that feels like an app: viewport, touch, scroll, safe areas, the software keyboard, the colour of the status bar. Almost every item is one declaration.

## Where this applies

- A web app used on a phone, in the browser or installed on the home screen. React Native and Expo are another stack: say so and go by the project's own tools.
- The rules of the project and of the owner win, and so does what the design system already sets. A request to fix one thing is not a reason to add the whole baseline: fix it, and name what else was noticed in one line.
- Motion itself (springs, sheets, transitions) is in `frontend:motion`; the Apple look and the way a sheet follows the finger are in `frontend:apple-design`.
- A manifest, icons, a service worker and push are not covered here: take them from the current documentation of the platform and of the project's tools. Two facts that decide the plan: on an iPhone web push works only for an app added to the home screen (iOS 16.4 and later), and a service worker needs HTTPS.

## Rules

1. Each fix has a reason and is applied where the reason holds. `user-select: none` is right on a button and a defect on text.
2. The browser is asked what it can do: `(hover: hover)`, `(pointer: fine)`, `env()`, `dvh`. No guessing by the user agent or the width of the screen.
3. Touch and mouse live together: a tablet with a trackpad, a laptop with a touch screen. Write for both at once.
4. Zoom is never disabled: `user-scalable=no` and `maximum-scale=1` take it away from people who need it. The cause of the unwanted zoom is the font size of the field.
5. CSS or a meta tag before JavaScript.
6. The device toolbar of a desktop browser is not a phone. What was not seen on a real one is named as not checked.

## By symptom

| What is seen | Fix | Section |
| --- | --- | --- |
| Hover stays on after a tap | hover styles under `@media (hover: hover) and (pointer: fine)` | 1 |
| Grey or blue flash on tap | `-webkit-tap-highlight-color: transparent` | 2 |
| Bottom bar hidden under the browser, wrong height | `100dvh` | 3 |
| The page zooms into a field | font size of the field from 16px | 4 |
| A tap feels late | answer on press, `touch-action: manipulation` | 5 |
| Pulling down reloads the page | `overscroll-behavior` | 6 |
| Content under the notch or the home bar | `viewport-fit=cover` with `env(safe-area-inset-*)` | 7 |
| A long press selects the label of a button | `user-select: none` on controls | 8 |
| The page moves while a carousel is swiped | `touch-action: pan-y` | 9 |
| The status bar has the wrong colour | `theme-color`, the manifest, the background of the page | 10 |
| Fine on the laptop, wrong on the phone | a real device | 11 |

## Fixes

### 1. Hover that stays after a tap

A touch screen has no hover, so the browser applies `:hover` at the first tap and keeps it until the next tap elsewhere.

```css
@media (hover: hover) and (pointer: fine) {
  .button:hover { background: var(--button-hover); }
}
```

Tailwind 4 already puts its `hover:` variant under `(hover: hover)`; in Tailwind 3 that is `future.hoverOnlyWhenSupported`. A touch needs its own answer: `:active`, section 5. An action that shows up only on hover does not exist on a phone.

### 2. The flash on tap

```css
html { -webkit-tap-highlight-color: transparent; }
```

This removes the only feedback the browser gave, so every control gets its own `:active` state in the same change.

### 3. The height of the screen

`100vh` is the height with the browser bars hidden. When the page opens they are visible, and whatever is pinned to the bottom is under them.

```css
.app { height: 100dvh; } /* an app shell, a drawer, a first screen: follows the visible area */
```

`dvh` changes while the browser bars hide. If the first screen of a long page visibly jumps because of that, `min-height: 100svh` there is the exception: the smallest height, it does not move. In Tailwind these are `h-dvh` and `min-h-svh`.

### 4. The zoom into a field

Safari on an iPhone zooms the page when the focus lands on a field with text under 16px.

```css
input, textarea, select { font-size: 16px; }
```

If the design wants smaller fields on a desktop, the rule goes under `@media (pointer: coarse)`.

The keyboard is chosen in the same place: `inputmode="numeric"` for a code, `inputmode="decimal"` for an amount, `type="email"` and `type="tel"`, `autocapitalize="none"` and `autocorrect="off"` for a login, `autocomplete="one-time-code"` for a code from a message, `enterkeyhint` for the label of the return key.

- An amount: the decimal keyboard has the separator of the phone's language, a comma in Ukrainian, and `parseFloat("12,5")` is 12. The text is parsed by a function that takes both, and the server checks the amount again.
- An API key or a token goes into a masked field with `autocomplete="off"` and `spellcheck="false"`, and never into the address of a page.

### 5. A tap that feels late

Two causes. The browser may wait for a second tap, because a double tap zooms: `touch-action: manipulation` says there will be none. And the button answers only when the finger leaves: the answer belongs to the press.

```css
:where(button, a, [role="button"]) { touch-action: manipulation; } /* :where: a drag handle overrides it */

.button { transition: transform 100ms ease-out, background-color 100ms ease-out; }
.button:active { transform: scale(0.97); }
```

The easing and the duration come from the project's tokens when it has them. The action itself still happens on `click`: on `pointerdown` a person could not change their mind. If `:active` does not show on an iPhone, the page has no touch listener: an empty passive `touchstart` listener on the root of the app turns it on (React puts its own there).

### 6. Pull to refresh and the rubber page

```css
html, body { overscroll-behavior: none; }                        /* an app with its own scroll areas */
.sheet-content { overflow-y: auto; overscroll-behavior: contain; } /* the page behind does not move */
```

In Safari the property does nothing on an area whose content fits without scrolling: a short list in a sheet can still drag the page, so check that case. A page that is read like a document keeps pull to refresh. An app installed on the home screen has no reload button: when pulling is switched off there, the app needs its own way to refresh the data. No `touchmove` with `preventDefault()` for this: it blocks scrolling and costs frames.

### 7. Notch, Dynamic Island, home bar

Without the first step the page is kept inside the safe area and the bands around it show the background. With it the page goes edge to edge, and the content is moved back by the insets. The first step without the second puts the header under the notch.

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
```

```css
/* The inset is added to the padding the element has: alone it is zero on a phone without a notch */
.app-header { padding-top: calc(0.75rem + env(safe-area-inset-top, 0px)); }
.bottom-bar { padding-bottom: calc(0.5rem + env(safe-area-inset-bottom, 0px)); }
.sheet { padding-bottom: calc(1rem + env(safe-area-inset-bottom, 0px)); }
.page {
  padding-left: max(1rem, env(safe-area-inset-left, 0px));   /* a phone turned on its side */
  padding-right: max(1rem, env(safe-area-inset-right, 0px));
}
```

These lines stand after a `padding` shorthand of the same element, or it wipes them out. Headers, bottom bars, sheets and toasts need this. The side insets matter only in landscape.

### 8. A long press on a button

```css
button, [role="button"], .tab, .chip, .drag-handle {
  -webkit-user-select: none; /* Safari before 27.3 knows only this one */
  user-select: none;
  -webkit-touch-callout: none;
}
```

Never on `body`: people copy addresses, amounts, order numbers and error messages. A value that is meant to be copied gets a copy button as well. Not a secret: a key or a token is shown masked, and other apps can read the clipboard.

### 9. A swipe that moves the page

`touch-action` names what the browser may still do with the gesture.

```css
.carousel { touch-action: pan-y; }        /* sideways is ours, the page still scrolls */
.sheet-handle { touch-action: pan-x; }    /* up and down is ours */
.drawing-area { touch-action: none; }     /* everything is ours: nobody scrolls past this element */
```

A carousel of plain slides needs no script: `scroll-snap-type: x mandatory` on the track and `scroll-snap-align: start` on the slides.

### 10. The colour of the status bar

```html
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff" />
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0a0a0a" />
<meta name="color-scheme" content="light dark" />
```

The value is the colour at the very top of the page, not the brand colour. Chrome on Android uses it in a tab too. Safari from version 26 uses it only for an installed app; in a tab it takes the colour from the page, so `body` and the header need the right background as well.

An installed app also reads `theme_color` and `background_color` of the manifest; on an iPhone `apple-mobile-web-app-status-bar-style` is `default`, `black` or `black-translucent` (the last one puts the page under the status bar, so section 7 is required). When the theme is switched inside the app, a script updates the tags. In Next.js these are the `viewport` export.

### 11. A real phone

Hover that stays, the flash, the browser bars, the zoom, overscroll, the insets and the keyboard do not show up in emulation. The simulator of Xcode is closer, but it has no touch.

- Opening the dev server to the local network (`vite --host`) is the owner's step: ask first. Everyone in that network can then open it, and through its proxy the backend behind it. So: a home or office network, test data, no production keys, a current version of the dev server, and stop it when the check is done.
- Over plain HTTP on a local address there is no service worker, no push and no clipboard. These are checked on the project's HTTPS test address with test data; a tunnel to the internet is the owner's decision too.
- Inspecting: Safari on the Mac, the Develop menu, the name of the phone; `chrome://inspect` for Android.
- An older phone as well as a new one, with the keyboard open, once on its side.
- An app meant for the home screen is checked from the home screen: the bars, the insets and the storage differ from a tab. A script that asks whether it is installed checks both `(display-mode: standalone)` and `(display-mode: fullscreen)`: on an iPhone an installed app can report the second one. The answer is for the look only, never for access or limits.

## Baseline

For a new app, or when the owner asked to go through the whole list. Values the project already has stay.

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content" />
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff" />
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0a0a0a" />
```

```css
html {
  -webkit-tap-highlight-color: transparent;
  -webkit-text-size-adjust: 100%; /* the text does not grow when the phone is turned */
}
html, body { overscroll-behavior: none; } /* not on a site that is read like a document */

input, textarea, select { font-size: 16px; }
:where(button, a, [role="button"]) { touch-action: manipulation; }
:where(button, [role="button"]) { -webkit-user-select: none; user-select: none; }
:where(button:active, a:active, [role="button"]:active) { opacity: 0.7; } /* in place of the flash; the project's own state wins */
```

`interactive-widget=resizes-content` makes the keyboard shrink the page, so a field pinned to the bottom stays visible. Chrome on Android has it, Safari only from 27.3: on an older iPhone check a screen with a field at the bottom by hand, and use `visualViewport` if the field is covered.

## Before you finish

| Not this | This |
| --- | --- |
| `user-scalable=no`, `maximum-scale=1` | fields from 16px |
| `:hover` outside a media query | `(hover: hover) and (pointer: fine)` |
| `100vh` for an app or a bottom bar | `100dvh` |
| A first screen that jumps while the page scrolls | `100svh` on it |
| The answer to a tap only after `click` | `:active` |
| `user-select: none` on `body` | only on controls |
| `touch-action: none` where people scroll | `pan-x` or `pan-y` |
| `viewport-fit=cover` with no insets, or insets without it | both together |
| One `theme-color` for two themes | one per theme |
| «Fixed», after emulation only | what was seen on a phone, and what was not checked |

---

Derived from the skill `mobile-native` of emilkowalski/skills (MIT) and changed for this library.
