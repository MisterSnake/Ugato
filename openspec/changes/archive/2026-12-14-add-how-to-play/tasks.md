# Tasks

Every task is one Red-Green-Refactor cycle. Red: write the failing test and run it to see it fail. Green: write the minimal code that makes it pass. Refactor: clean up while `npm test` stays green. Run all commands from `frontend/`.

## 1. Scene data helpers

- [x] 1.1 `boardFromRows` turns text rows into a `Board`: letters map to owners, uppercase is taken, lowercase is taken and disabled, `.` is empty, and rows of unequal length are rejected. Verify with `npm test -- src/howToPlay/boardFromRows.test.ts`.
  - Red: tests in `src/howToPlay/boardFromRows.test.ts` for each cell kind and for an unequal row.
  - Green: `src/howToPlay/boardFromRows.ts`.
  - Refactor: keep the error message explicit about which row is wrong.
- [x] 1.2 Scene navigation: section position ("Basics 3 of 6", "More rules 2 of 4"), Previous and Next targets (the index, the checkpoint, the next scene, "Back to lobby" on the last scene) and the checkpoint's targets. Verify with `npm test -- src/howToPlay/sceneNav.test.ts`.
  - Red: tests over a small fake catalog of 2 + 2 scenes, covering every edge of the "Moving between scenes" and "Checkpoint after the basics" requirements.
  - Green: `src/howToPlay/sceneNav.ts`, written as pure functions over the scene list.
  - Refactor: share the section-filtering logic between position and navigation.
- [x] 1.3 `sceneLifetimeMs`: returns the shortest running countdown (the current player's clock while it runs, the vote, the preparation or the inactivity alert), or `null` when nothing runs. Verify with `npm test -- src/howToPlay/sceneLifetime.test.ts`.
  - Red: one test per countdown kind, one with several countdowns, one with none, and one where a clock is shown but not running.
  - Green: `src/howToPlay/sceneLifetime.ts`, reusing `isClockRunning` from `src/game/clock.ts`.
  - Refactor: none expected beyond naming.

## 2. Scene catalog

- [x] 2.1 The catalog lists the 7 scenes with the titles and sections of the "Scenes in two sections" requirement, in order, each with a short text. Verify with `npm test -- src/howToPlay/scenes.test.ts`.
- [x] 2.2 The simulated game "A game in action" has the content of the "Simulated game" requirement: it starts on an empty board on the user's turn, the three players take turns, and it ends with exactly one U scored by the user. "Choosing between Us" and "Winning" have the content of the "Basics scenes" requirement. Verify with `npm test -- src/howToPlay/scenes.test.ts`.
- [x] 2.3 The More rules scenes have the content of the "More rules scenes" requirement. Verify with `npm test -- src/howToPlay/scenes.test.ts`.
- [x] 2.4 Invariants hold on every scene and step: the score equals the number of disabled Us of that player, candidates contain the last move, the current player has not left, and `sceneLifetimeMs` is at most 60 s or `null`. Verify with `npm test -- src/howToPlay/scenes.test.ts`.

## 3. Scene stage

- [x] 3.1 The stage renders a scene with the real `GameScreen` or `WinnerScreen`, and `InactivityAlert` inside the stage when the scene has one. Verify with `npm test -- src/howToPlay/SceneStage.test.tsx`.
  - Red: tests that "Your turn!" and the board appear for scene 1, "You win!" for "Winning", and the alert's "I'm here" for "Leaving and inactivity".
  - Green: `src/howToPlay/SceneStage.tsx`, with no-op callbacks (design decision 6).
  - Refactor: one `NOOP` constant shared by every callback.
- [x] 3.2 Server actions do nothing: a mouse click on an empty cell leaves it empty, and "Leave game", "Propose ending", "Confirm", "End game", "I am ready" and "Close" keep the scene open and send nothing. Local interactions still work: "+" zooms the board, and "Next" in the turn bar shows "Choose your U (2 of 2)". Verify with `npm test -- src/howToPlay/SceneStage.test.tsx`.
  - Red: tests with `FakeResizeObserver` and user-event.
  - Green: whatever the tests show is missing.
  - Refactor: none expected.
- [x] 3.3 The simulated game plays by itself: each step shows after the one before, other players take their turns, the point scored shows "+1" and "You scored!" with the U animation, and the game plays again at its end. Verify with fake timers in `npm test -- src/howToPlay/SceneStage.test.tsx`.
  - Red: a test on "Scoring a U" that advances the timers.
  - Green: a timeout in the stage (design decision 4).
  - Refactor: name the delay constant.
- [x] 3.4 Restart: when `sceneLifetimeMs` elapses, the stage remounts with its initial state (the vote seconds go back to the start value, and a zoom the user set is reset). Verify with fake timers in `npm test -- src/howToPlay/SceneStage.test.tsx`.
  - Red: a test on "Voting to end" that advances past 30 s.
  - Green: `run` state and `key` remount (design decision 5).
  - Refactor: clear the timer on unmount, and test that no update happens after unmount.

## 4. Guide pages

- [x] 4.1 The index shows the two sections with their scene titles, "Start" and "Back to lobby", and choosing a title opens that scene. Verify with `npm test -- src/howToPlay/HowToPlay.test.tsx`.
  - Red: tests for the "How-to-play index" requirement's scenarios.
  - Green: `src/howToPlay/HowToPlay.tsx` with its page state and the index.
  - Refactor: render the section list from the catalog, not from hard-coded titles.
- [x] 4.2 The scene page shows the stage, the title, the section position, the text, and "Index", "Previous" and "Next", following `sceneNav`. Verify with `npm test -- src/howToPlay/HowToPlay.test.tsx`.
  - Red: tests for the "Scene layout" and "Moving between scenes" scenarios, including "Back to lobby" on the last scene.
  - Green: the scene page.
  - Refactor: none expected.
- [x] 4.3 The checkpoint shows "You know enough to play!" with "More rules", "Back to lobby" and "Previous", and Basics never leads straight into More rules. Verify with `npm test -- src/howToPlay/HowToPlay.test.tsx`.
  - Red: tests for the "Checkpoint after the basics" scenarios.
  - Green: the checkpoint page.
  - Refactor: none expected.
- [x] 4.4 The page title is "How to play - U Cat" on every guide page, never "Your turn! - U Cat", and the previous title comes back on exit. Verify with `npm test -- src/howToPlay/HowToPlay.test.tsx`.
  - Red: a test that opens scene 1 (the user's turn), checks `document.title`, then exits.
  - Green: the title effect (design decision 8).
  - Refactor: none expected.
- [x] 4.5 Guide styles: the stage contains `.game` and the fixed backdrops, and the caption stays visible. Verify by hand with `npm run dev`: the preparation overlay and the inactivity alert cover only the stage, the caption buttons work under them, and the board fits on a phone-sized viewport in portrait and in landscape.
  - Red: a test that the stage element has the `how-to-play-stage` class and the caption buttons are not inside it. The layout itself cannot be tested in jsdom.
  - Green: the CSS in `src/index.css` (design decision 7).
  - Refactor: reuse the existing card, button and spacing tokens.

## 5. App and lobby integration

- [x] 5.1 The lobby shows a "How to play" button next to "Create game" that stays enabled while connecting and while disconnected. Verify with `npm test -- src/screens/HomeScreen.test.tsx`.
  - Red: tests for the "How to play button in the lobby" scenarios.
  - Green: the `onHowToPlay` prop and the button in `HomeScreen.tsx`.
  - Refactor: none expected.
- [x] 5.2 `App` opens the guide from the lobby and "Back to lobby" returns to it. The guide sends nothing on the socket, and the lobby list keeps updating meanwhile. Verify with `npm test -- src/App.test.tsx`.
  - Red: tests with `FakeWebSocket`: the messages sent before and after opening the guide, and a `games_list` that arrives while in the guide and shows up after returning.
  - Green: the `how-to-play` view, with `viewAfterConnectionLoss` and `viewAfterServerError` leaving it unchanged.
  - Refactor: none expected.
- [x] 5.3 Idle disconnect in the guide: the alert appears after 1 minute without input even while the scene countdowns run. With no reaction, the connection closes, the user stays in the guide, and the lobby is in its idle-disconnected state on return. Verify with fake timers in `npm test -- src/App.test.tsx`.
  - Red: tests for the `idle-disconnect` delta scenarios.
  - Green: add the view to `IDLE_SCREENS`, and keep the view in `disconnectIdle` when it is the guide.
  - Refactor: none expected.

## 6. Final checks

- [x] 6.1 Run `npm run lint`, `npm run build` and `npm test`, and verify all three pass with no new warnings.
- [x] 6.2 Walk through the guide in `npm run dev` with a mouse and with touch emulation, and verify every scene against its explanation and the `game-play` rules. Check in particular that "The U shape" shows four valid orientations and a foreign notch, and that nothing in any scene contradicts the server.
- [x] 6.3 Run `openspec validate add-how-to-play` and verify it passes. The only warning allowed is the length of the modified `idle-disconnect` requirement "Screens covered by the inactivity period": it was already close to the limit, and an existing requirement is not split in this change.

## Workflow follow-up

- Archive the change after review, then verify that `openspec/specs/how-to-play/spec.md` exists and that `idle-disconnect` contains the guide.
