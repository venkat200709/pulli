# 0006: The Studio

Date: 29 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| The page is a pure projection of the event log, live or finished | One function turns events into what is on screen, so a reload, a lost connection and a shared link all show the same run | Nothing planned |
| Motion and TanStack Query are not installed yet | The line is drawn with CSS on the arcs, and there is one live stream and no cached lists. Both would be unused weight on the first page | Phase 3, when runs are listed and compared |
| TypeScript 5.9 instead of 7 | The tool that writes the types from the API contract does not run on 7 yet | A release of `openapi-typescript` that does |
| API types are generated, and CI fails when they are out of date | A changed field shows up as a type error, not as a broken page | Nothing planned |
| The browser only talks to the site, which passes `/api` on to the API | One origin: no CORS, a strict content policy, and the API address stays out of the browser | A public API |
| Scripts and styles need a nonce, and nothing loads from another site | Model text is on the page, so nothing it says may ever run | Nothing planned |
| The chosen theme is kept in a cookie | The server then sends the right colours at once, with no flash | Accounts |
| The wordmark is an outline | The Tamil font is 196 KB, and the mark is the only Tamil on the first page | Nothing planned |
| Colours in code are paler than the three state colours | Amber, teal and pink mean open, holds and repairing. Code must not look like a state | Nothing planned |
| On a phone the border becomes a strip that stays at the top | The state of the line must be visible while reading the code | A better idea from someone who uses it |
| Browser tests replay recorded model answers | The model takes minutes on a CPU. One draft is weakened by hand, and says so, because the model has not yet written a bad one for storage. Its repair is a real answer | A recorded draft that fails by itself |
