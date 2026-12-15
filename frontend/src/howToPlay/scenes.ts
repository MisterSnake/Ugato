import type { Board, GameState, Player } from '../game/types'
import { boardFromRows } from './boardFromRows'
import type { Scene, ScriptStep } from './types'

const ME = 'You'

const PLAYERS: Player[] = [
  { name: ME, color: 'red' },
  { name: 'Ana', color: 'blue' },
  { name: 'Luis', color: 'green' },
]

const OWNERS = { A: ME, B: 'Ana', C: 'Luis' }

const board = (rows: string[]): Board => boardFromRows(rows, OWNERS)

const EMPTY_ROWS = Array.from({ length: 6 }, () => '........')

/** A game of the three players with nothing special going on. */
function gameState(overrides: Partial<GameState> = {}): GameState {
  return {
    board: board(EMPTY_ROWS),
    turnOrder: PLAYERS.map(({ name }) => name),
    currentPlayer: ME,
    phase: 'mark',
    scores: { [ME]: 0, Ana: 0, Luis: 0 },
    leftPlayers: [],
    lastMove: null,
    endProposalsLeft: { [ME]: 2, Ana: 2, Luis: 2 },
    vote: null,
    timer: 'none',
    clocks: null,
    chooseMsLeft: null,
    preparation: null,
    ...overrides,
  }
}

interface Move {
  by: string
  at: [row: number, col: number]
  caption: string
  ms: number
  /** The 5 cells of the U this move completes. */
  scored?: [number, number][]
}

const MOVES: Move[] = [
  { by: ME, at: [2, 2], caption: 'You mark a cell', ms: 1800 },
  { by: 'Ana', at: [0, 0], caption: 'Ana marks a cell', ms: 1200 },
  { by: 'Luis', at: [5, 7], caption: 'Luis marks a cell', ms: 1200 },
  { by: ME, at: [2, 3], caption: 'Build a U with your cells', ms: 1800 },
  { by: 'Ana', at: [0, 1], caption: 'Ana marks a cell', ms: 1200 },
  { by: 'Luis', at: [5, 6], caption: 'Luis marks a cell', ms: 1200 },
  { by: ME, at: [2, 4], caption: 'A row of 3', ms: 1800 },
  { by: 'Ana', at: [4, 0], caption: 'Ana marks a cell', ms: 1200 },
  { by: 'Luis', at: [4, 7], caption: 'Luis marks a cell', ms: 1200 },
  { by: ME, at: [1, 2], caption: 'One more arm to go', ms: 2200 },
  { by: 'Ana', at: [4, 1], caption: 'Ana marks a cell', ms: 1200 },
  { by: 'Luis', at: [3, 7], caption: 'Luis marks a cell', ms: 1200 },
  {
    by: ME,
    at: [1, 4],
    caption: 'A U! You score 1 point',
    ms: 3500,
    scored: [[1, 2], [1, 4], [2, 2], [2, 3], [2, 4]],
  },
  // The game goes on, and Luis scores a U that opens to the left.
  { by: 'Ana', at: [3, 3], caption: 'The game goes on', ms: 1800 },
  { by: 'Luis', at: [0, 7], caption: 'Luis marks a cell', ms: 1200 },
  { by: ME, at: [0, 6], caption: 'You mark a cell', ms: 1200 },
  { by: 'Ana', at: [3, 4], caption: 'Ana marks a cell', ms: 1200 },
  {
    by: 'Luis',
    at: [3, 6],
    caption: 'Luis scores: a U facing left',
    ms: 6000,
    scored: [[3, 6], [3, 7], [4, 7], [5, 7], [5, 6]],
  },
]

/**
 * A whole scripted game, one step per move. The cells of a scored U are written
 * out in the script, not found: the game's rules live on the server.
 */
function playScript(moves: Move[]): ScriptStep[] {
  const names = PLAYERS.map(({ name }) => name)
  const first = gameState({ board: board(EMPTY_ROWS) })
  const steps: ScriptStep[] = [
    { state: first, caption: 'Your turn: mark a cell', ms: 800 },
  ]
  let state = first
  for (const { by, at, caption, ms, scored } of moves) {
    const cells = state.board.map((row) => [...row])
    const [row, col] = at
    cells[row][col] = { owner: by, disabled: false }
    for (const [r, c] of scored ?? []) cells[r][c] = { owner: by, disabled: true }
    const next = names[(names.indexOf(by) + 1) % names.length]
    state = {
      ...state,
      board: cells,
      currentPlayer: next,
      lastMove: { row, col },
      scores: scored ? { ...state.scores, [by]: state.scores[by] + 1 } : state.scores,
    }
    steps.push({ state, caption, ms, scored: scored ? by : undefined })
  }
  return steps
}

const GAME_STEPS = playScript(MOVES)

/** The choose scene after the user confirms a U: it scores, and the turn passes. */
const afterChoice = (rows: string[], caption: string): ScriptStep => ({
  state: gameState({
    board: board(rows),
    currentPlayer: 'Ana',
    scores: { [ME]: 1, Ana: 0, Luis: 0 },
    lastMove: { row: 2, col: 3 },
  }),
  caption,
  ms: 6000,
  scored: ME,
})

const MIXED_ROWS = [
  '........',
  '..B.....',
  '.A..C.A.',
  '........',
  '...B....',
  '......A.',
]

export const SCENES: Scene[] = [
  {
    id: 'game',
    section: 'basics',
    title: 'A game in action',
    text: 'Take turns marking cells. Form a U of 5 of your cells to score.',
    players: PLAYERS,
    me: ME,
    steps: GAME_STEPS,
    bare: true,
    show: { kind: 'game', state: GAME_STEPS.at(-1)!.state },
  },
  {
    id: 'choosing',
    section: 'basics',
    title: 'Choosing between Us',
    text: 'One mark can complete two Us. Pick the one to score.',
    players: PLAYERS,
    me: ME,
    bare: true,
    outcomes: [
      afterChoice(
        ['.B......', '..a.a.C.', '..aaaA..', '...A.A..', '..C..B..', '........'],
        'You scored the first U',
      ),
      afterChoice(
        ['.B......', '..A.A.C.', '..Aaaa..', '...a.a..', '..C..B..', '........'],
        'You scored the second U',
      ),
    ],
    show: {
      kind: 'game',
      state: gameState({
        board: board([
          '.B......',
          '..A.A.C.',
          '..AAAA..',
          '...A.A..',
          '..C..B..',
          '........',
        ]),
        phase: 'choose',
        lastMove: { row: 2, col: 3 },
        candidates: [
          [
            { row: 1, col: 2 },
            { row: 1, col: 4 },
            { row: 2, col: 2 },
            { row: 2, col: 3 },
            { row: 2, col: 4 },
          ],
          [
            { row: 2, col: 3 },
            { row: 2, col: 4 },
            { row: 2, col: 5 },
            { row: 3, col: 3 },
            { row: 3, col: 5 },
          ],
        ],
      }),
    },
  },
  {
    id: 'winning',
    section: 'basics',
    title: 'Winning',
    text: 'When the board is full, the most points wins.',
    players: PLAYERS,
    me: ME,
    show: {
      kind: 'winner',
      gameOver: {
        winners: [ME],
        scores: { [ME]: 3, Ana: 2, Luis: 1 },
        reason: 'board_full',
        // The winner screen does not draw it, so it only has to be full.
        board: board([
          'aaaaab',
          'aaaabb',
          'aabbbb',
          'abbbCC',
          'aaaccA',
          'cccBAB',
        ]),
      },
    },
  },
  {
    id: 'getting-ready',
    section: 'more',
    title: 'Getting ready',
    text: 'A short countdown before play. It ends early when everyone is ready.',
    players: PLAYERS,
    me: ME,
    bare: true,
    show: {
      kind: 'game',
      state: gameState({
        preparation: { secondsLeft: 25, ready: 1, total: 3, youReady: false },
      }),
    },
  },
  {
    id: 'voting',
    section: 'more',
    title: 'Voting to end',
    text: 'Propose ending early. If more than half vote to end, the game is over.',
    players: PLAYERS,
    me: ME,
    bare: true,
    showPropose: true,
    show: {
      kind: 'game',
      state: gameState({
        board: board(MIXED_ROWS),
        currentPlayer: 'Ana',
        lastMove: { row: 2, col: 6 },
        endProposalsLeft: { [ME]: 2, Ana: 1, Luis: 2 },
        vote: {
          proposer: 'Ana',
          voted: 1,
          total: 3,
          secondsLeft: 30,
          yourVote: null,
        },
      }),
    },
  },
  {
    id: 'clocks',
    section: 'more',
    title: 'Clocks',
    text: 'In timed games, your clock runs only on your turn. At zero, you lose the turn.',
    players: PLAYERS,
    me: ME,
    bare: true,
    show: {
      kind: 'game',
      timedOut: 'Luis',
      state: gameState({
        board: board(MIXED_ROWS),
        timer: 'normal',
        clocks: { [ME]: 24_000, Ana: 38_000, Luis: 30_000 },
        lastMove: { row: 4, col: 3 },
      }),
    },
  },
  {
    id: 'leaving',
    section: 'more',
    title: 'Leaving and inactivity',
    text: 'Players who leave stay faded. Idle for too long, and you are removed.',
    players: PLAYERS,
    me: ME,
    bare: true,
    show: {
      kind: 'game',
      removed: 'Luis',
      inactivityAlert: { seconds: 20 },
      state: gameState({
        board: board(MIXED_ROWS),
        leftPlayers: ['Luis'],
        lastMove: { row: 4, col: 3 },
      }),
    },
  },
]
