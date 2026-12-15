# Design

## Context

See proposal.md for the motivation and specs/how-to-play/spec.md for the behavior.

The pieces this design builds on:

- `App.tsx` is a screen state machine with no router. The lobby (`HomeScreen`) opens every other view through callbacks.
- `GameScreen` and `WinnerScreen` only render what they receive. They take a `GameState` or a `GameOver` plus callbacks (`onMark`, `onChoose`, `onPropose`, `onVote`, `onReady`, `onLeave`, `onClose`) and never touch the socket. Some interactions live inside them: touch selection, moving between candidate Us, zoom and pan, the pressed state of "I am ready".
- `InactivityAlert` is rendered by `App`, outside `GameScreen`.
- Countdowns are computed in the client from the object that carries them (`useCountdown`, `VotePanel`'s interval). With no server, nothing ends them.
- `.game` is `height: 100dvh`. `.preparation-backdrop` and `.idle-backdrop` are `position: fixed; inset: 0`.
- `GameScreen` sets `document.title` to "Your turn! - U Cat" while it is the user's turn and restores the previous title when it unmounts.
- `src/test/gameState.ts` already builds game states for tests (`makeState`, `emptyBoard`).

## Goals / Non-Goals

**Goals:**
- Scenes render the production components unchanged, with no new props and no tutorial flag, so the guide cannot drift from the game.
- Scene content is plain data that can be read and reviewed at a glance, and that tests can check.
- The guide is self-contained: one entry point in `App`, nothing shared with the socket.

**Non-Goals:**
- No game rules in the client. Scenes never detect Us or compute scores: the cells of a scored U are written out in the script. Only the turn order and placing a mark are applied.
- No interactive tutorial: the user never has to play. The simulated game plays by itself.
- No translations: English only, like the rest of the UI.
- No deep links or URL routing to scenes.

## Decisions

### 1. One `how-to-play` view in `App`; the guide manages its own pages

`App` gets a view `{ screen: 'how-to-play' }` and a `HomeScreen` prop `onHowToPlay`. Inside, a `HowToPlay` component holds its own page state: `index`, `scene(i)` or `checkpoint`. It calls `onExit` for every "Back to lobby".

- The view is added to `IDLE_SCREENS`.
- `viewAfterConnectionLoss` and `viewAfterServerError` return the view unchanged.
- `disconnectIdle` keeps the user in the view. It still sets the lobby to its idle-disconnected state. This is the `idle-disconnect` delta.

*Alternative:* modelling each page as its own `App` view. Rejected: it spreads guide-only navigation through the connection state machine, which has nothing to do with it.

### 2. Scene catalog as data

`src/howToPlay/scenes.ts` exports an ordered list. Each scene has:

```
{ id, section: 'basics' | 'more', title, text,
  players: Player[], me: string,
  show: { kind: 'game', state, failedVote?, timedOut?, removed?, inactivityAlert? }
      | { kind: 'winner', gameOver },
  steps?: { state, caption, ms, scored? }[] }   // a game that plays by itself, ending on `state`
```

Section, position ("Basics 3 of 6"), Previous/Next targets and the checkpoint all come from pure functions over this list, such as `sceneNav(index)`. Those functions get unit tests.

The user is the player "You", which reads naturally in the player list and the turn bar. The others are "Ana" and "Luis", with fixed colors.

### 3. Boards written as text

A helper, `boardFromRows(rows, owners)`, turns rows such as `"..AA.b.."` into a `Board`. Each letter maps to a player. Uppercase means taken, lowercase means taken and disabled, and `.` means empty. Scenes stay readable and their shapes can be checked by eye.

Boards are small (about 8 x 6) so that every U is readable when fitted. The size can vary per scene: "The U shape" needs room for four Us.

*Alternative:* building boards with `makeState` and lists of cells. Rejected: the shapes become invisible in review.

### 4. Simulated game as steps

The scene "A game in action" has `steps`: one per move, each with the full game state after it, a caption of a few words, how long it stays (`ms`) and, for the move that scores, who scored. A small `playScript` helper builds the states from a list of moves (who, where, and for a scoring move the 5 cells of the U). The stage shows one step at a time, so `GameBoard` sees each board change and plays its real mark and U animations. A scoring step also shows a large "+1" and "You scored!" over the game. `sceneLifetimeMs` includes the sum of the steps, so the scene plays again when it ends.

### 5. Restart = remount with a new key

The stage renders the scene under `key={`${sceneId}-${run}`}`. A pure function, `sceneLifetimeMs(scene)`, returns how long the shortest running countdown lasts: the current player's clock if it runs, the vote, the preparation or the inactivity alert. It returns `null` when nothing runs. The stage sets one timeout for that long and then increments `run`.

A remount resets everything at once: the countdowns, zoom and pan, the touch selection, the candidate shown, and the pressed "I am ready". Opening a scene also starts at run 0, which gives "fresh scene on return" for free.

*Alternative:* adding a `paused` prop to the countdown components. Rejected by the user: it touches production components. Watching the shown value reach zero was also rejected: the components do not expose it.

### 6. Server actions are no-ops

Every callback that would message the server is passed as a function that does nothing: `onMark`, `onChoose`, `onPropose`, `onVote`, `onReady`, `onLeave`, `onClose`, and `onAnswer` of the alert. The components keep their real look and their local behavior. For example, `GameScreen` clears the touch selection after "Mark". No button is disabled or restyled for the guide.

### 7. The stage contains the game screen and its overlays

The page is a column: the stage on top (`flex: 1`) and the caption below it (title, position, text, Index / Previous / Next). Guide-only CSS:

- `.how-to-play-stage { position: relative; contain: layout paint; overflow: hidden }`. Layout containment makes the stage the containing block of `position: fixed` descendants, so `.preparation-backdrop` and `.idle-backdrop` cover the stage only, and the caption stays usable.
- `.how-to-play-stage .game { height: 100% }` overrides `100dvh` inside the stage.

`InactivityAlert` is rendered inside the stage for scene 10. Its `aria-modal` describes a dialog that does not really block the page. This is accepted for a demonstration, and the caption explains it.

### 8. Page title

The guide sets `document.title` to "How to play - U Cat" in an effect keyed on the page and the run. Parent effects run after their children's, so this overrides the "Your turn!" title that `GameScreen` sets on mount. On exit, the guide restores the title it found. A test checks that the title never says "Your turn!" while a scene is open.

## Risks / Trade-offs

- [A scene state that the server could never produce, such as two Us left undisabled, would teach a wrong rule.] → Every scene is reviewed against the `game-play` rules, and its explanation states the rule. A test asserts simple invariants on every scene: the score equals the number of disabled Us, and the candidates contain the last move.
- [A later change to the game components can make a scene look odd, for example a new required field in `GameState`.] → Scenes are typed as `GameState`, so the build breaks, and a test renders every scene.
- [Layout containment of fixed overlays depends on CSS support.] → `contain: layout` is widely supported. `transform: translateZ(0)` on the stage works as a fallback with the same effect.
- [Remounting at restart drops any zoom the user set.] → Accepted. Restarts happen only in timed scenes, at most every 30 s or so.
- [Running countdowns re-render often, and `GameScreen` already re-renders on every clock tick in a game.] → Same cost as a real game. Only one scene is mounted at a time.
