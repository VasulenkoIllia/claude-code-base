---
name: autonomous-run
description: Autonomous run through a plan or a ТЗ while the owner is away; this session dispatches, each task runs in its own new session, a choice takes the recommended option. Call this first, before any other step or reply, when the owner tells you to go through the plan without them («працюй автономно», «далі по плану сам», «до кінця плану без мене», «на ніч», "work autonomously", "finish the plan without me", "overnight"). Not for a single task or a session whose brief makes it a step of such a run.
---

# Autonomous run

The work goes on as on a usual day, at night or by day, only without the owner's clicks. What stops such a run is the desktop app, not the rules: without a card it starts a session only in a turn that a message of the owner began, or in a turn begun by a step session's report while every turn since that message was such a report. In a turn begun by anything else (the notification of a background command, a subagent's report, the brief of another session) it refuses, and the card left instead waits for a click for hours. A message the owner sends in the middle of a turn (it arrives marked as sent while you were working) begins no turn.

Only on the owner's own order in this session, never in a subagent. No dispatcher, go on as usual: a session whose brief calls it a step of a run (it follows the brief); an order that names one task, not a plan, a ТЗ or a queue. No `mcp__ccd_session__start_session` among the tools, loaded or deferred (a terminal session): say that the chain of sessions needs the desktop app and ask whether to work the queue here, task after task by the rules of the brief in section 3.

Until the final report the order replaces three things of the global rules and nothing else: the next-task card at a stage boundary (the dispatcher starts the next step), the question «Коміт і пуш» / «Лише коміт» (a step commits by its file list, without push), a quiz on a choice (the recommended option, written down).

## 1. Before the first step, while the owner is near
1. The right to start. A message of the owner began this turn (the order itself, or «Стартуй» after it): the right is there. Otherwise (the order came in the middle of a turn, or a session or a card started this session and no message of the owner has begun a turn here since) the app will refuse: end the turn at once with the reply button «Стартуй» and the message «Застосунок дає мені запускати нові сесії лише з ходу, який почало твоє повідомлення чи клік. Натисни „Стартуй“: запущу перший крок і скажу, чи пішло.» The checks below wait for the click; a task of yours in flight stays as it is and becomes step 1 after it. Never tell the owner the run will go on by itself before the first `start_session` with `user_asked` was accepted.
2. The queue. Name its source (the project's STATUS, its plan, the ТЗ) and list the steps in order, a line each; a step is one task that ends in one commit. A task of this session still in flight is step 1. More than 10 steps: after one message of the owner the app starts at most 10 sessions without a card. Do not ask: merge the smallest neighbouring tasks until ten steps cover the queue (a merged step still commits task by task) and say so.
3. The laptop. `pmset -g ps` says `AC Power`. `pmset -g assertions` names what holds the laptop awake; a third-party keep-awake utility may put it to sleep when its own timer ends, whatever the app does, and that timer is not in the output: the owner checks it. The lid stays open. The app's own keep-awake setting: read it with the app's settings tool, never change it. Name each thing that is off; fixing it is the owner's and does not hold the start.
4. The bounds: every step commits on its own; no push, no deploy, nothing on a server or on prod, no new remote repository.
5. Nothing of yours may run in the background when the first step starts: stop, or wait out in this turn, every background command, subagent, Workflow, monitor and wake-up. Its notification would begin a turn and break the chain.
6. The run block in the project's STATUS: the date, the owner's order word for word, the queue, the bounds, then the output of `git status --short` as the baseline. It outlives a compaction of this session: after one, read it before the next start.

Then, in the same turn, start step 1 and tell the owner in Ukrainian: the queue, what is off, the bounds, that step 1 runs.

## 2. The dispatcher
One per project, this session; it does no task of the queue itself.
- A step: `start_session` with `initiation: "user_asked"`, `context: "fresh"`, `wake_when_done: true`, `use_worktree: false` (the same folder), the brief of section 3. One step at a time. A task of this session that was in flight goes as step 1 with `context: "fork"` (it keeps this conversation), without `use_worktree` and `background`.
- A turn begun by a step's report: `git log -1 --format='%h %s'` and `git status --short`. The step's commit is there and nothing is new against the baseline: start the next step in the same turn, unless section 4 applies. Nothing else in that turn.
- Nothing in your own turns that ends later: no background command, no subagent, no Workflow, no monitor or wake-up, no long run.
- Something is broken (a leftover file, a red test outside the step): do not fix it here; put it into the next step's brief or make it a step of its own. What was in the baseline is not yours to touch.
- A report with no result yet (the step still works): one line, no calls; the app reports again when the step ends a later turn.
- The app refuses a start: propose the step as a card (`own_initiative`) and write «Ланцюжок став: застосунок відмовив у запуску кроку <N>. Потрібен твій клік по картці або повідомлення.» No retry and no way around; on the owner's next message dismiss the card if it is not clicked yet and start the step (a clicked card is that step). An error about a parameter is no refusal: fix the call.

## 3. The brief of a step
`title`: the step. `background` (at least 80 characters): the project, the run, where the queue and the run block are. `prompt`, in the language the owner writes in:
```
Крок <N> з <M> автономного прогону: <задача; файли чи область; що означає «готово»>.
Власник дав доручення диспетчеру, дослівно: «<слова власника>». Його поруч немає.
- Ти крок прогону, диспетчер уже є: скіл autonomous-run не викликай, нових сесій і карток не створюй. Тека спільна з диспетчером, так і треба: worktree не потрібен.
- Жодного питання власнику, також тих, яких вимагають правила (коміт, пуш, worktree, документи): де є вибір, бери рекомендований варіант і запиши його з причиною в блок прогону в STATUS проєкту.
- Гейти проєкту і рев'ю за глобальними правилами. Червоний гейт: одна спроба виправити; не вийшло: не коміть, напиши чому.
- Коміт сам, за списком своїх файлів, без пушу: доручення власника на цей прогін замінює питання про коміт і картку наступної задачі.
- Файли з базового `git status` у блоці прогону, крім файлів твоєї задачі, чужі: не чіпай і не коміть; мусиш їх міняти: зупинись і напиши звіт.
- Зупинись і напиши звіт замість дії, якщо крок вимагає: продуктового чи незворотного рішення; зміни бізнес-логіки, формул чи розрахунків, якої план чи ТЗ прямо не називає; видалення файлів, якого план не називає; пушу, деплою, сервера чи прод; нового віддаленого репозиторію.
- Від попереднього кроку: <поломка чи примітка; або «нічого»>.
Закінчи звітом: коміт (хеш), гейти, рішення, ухвалені за власника, що не зроблено і чому.
```

## 4. When the run stops
Start no further step when: a step left its gates red after the one fix; a step stopped at a decision or an action of the brief's stop list; a step ended without its commit; ten sessions were started since the owner's last message; the queue is done. A stop is not a failure: write the final report.

## 5. The final report
One message in Ukrainian, built from `git log`, the run block and the steps' reports, not from memory. Per step: the commit, the gates, the decisions taken for the owner. Then what stands and why, the files a stopped step left uncommitted (they stay out of that commit and push), and that nothing is pushed. From here the global rules are back: end the turn with their question about the push and its reply buttons.
