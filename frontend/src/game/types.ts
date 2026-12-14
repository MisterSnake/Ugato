export const COLORS = [
  'red',
  'blue',
  'yellow',
  'green',
  'orange',
  'purple',
] as const

export type Color = (typeof COLORS)[number]

export type TimerMode = 'none' | 'slow' | 'normal' | 'fast'

export interface CreateGameRequest {
  username: string
  color: Color
  gameName: string
  maxPlayers: number
  boardWidth: number
  boardHeight: number
  timer: TimerMode
}

export type Difficulty = 'easy' | 'medium' | 'hard' | 'very_hard'

export interface CreateAIGameRequest {
  username: string
  color: Color
  difficulty: Difficulty
  boardWidth: number
  boardHeight: number
  timer: TimerMode
}

export interface JoinGameRequest {
  gameName: string
  username: string
  color: Color
}

export type Role = 'host' | 'player'

export interface Player {
  name: string
  color: Color
  /** An AI player, played by the server. */
  ai?: boolean
}

export type GameStatus = 'waiting' | 'playing'

export interface GameSummary {
  name: string
  maxPlayers: number
  boardWidth: number
  boardHeight: number
  timer: TimerMode
  status: GameStatus
  /** For a game in progress, only those still in it. */
  players: Player[]
}

export interface Position {
  row: number
  col: number
}

/** A cell is `null` while it is empty. */
export type Cell = { owner: string; disabled: boolean } | null

/** Rows of cells, as `board[row][col]`. */
export type Board = Cell[][]

/** An open vote to end the game. */
export interface Vote {
  proposer: string
  /** How many have voted, the proposer included. */
  voted: number
  /** How many are still in the game. */
  total: number
  secondsLeft: number
  /** The user's own vote. Nobody learns what the others voted. */
  yourVote: 'end' | 'continue' | null
}

export interface VoteFailed {
  proposer: string
  endVotes: number
  continueVotes: number
}

/** The time the players get at the start, before play begins. */
export interface Preparation {
  /** Whole seconds left, rounded up. */
  secondsLeft: number
  /** How many players still in the game are ready. */
  ready: number
  /** How many players are still in the game. */
  total: number
  /** Whether the user is ready. Nobody learns which others are. */
  youReady: boolean
}

/** A started game. Players are identified by name. */
export interface GameState {
  board: Board
  turnOrder: string[]
  currentPlayer: string
  phase: 'mark' | 'choose'
  scores: Record<string, number>
  leftPlayers: string[]
  lastMove: Position | null
  /** How many more times each player can propose ending the game. */
  endProposalsLeft: Record<string, number>
  vote: Vote | null
  timer: TimerMode
  /** What is left on each clock, in ms. `null` in an untimed game. */
  clocks: Record<string, number> | null
  /** What is left to choose a U, in ms, while the choose clock runs. */
  chooseMsLeft: number | null
  /** The preparation while it lasts, `null` once play has begun. */
  preparation: Preparation | null
  /** Only sent to the player who has to choose a U. */
  candidates?: Position[][]
}

export interface TurnTimedOut {
  /** Who ran out of time and lost the turn. */
  player: string
}

export interface InactivityAlert {
  /** How long the alert waits for the answer. */
  seconds: number
}

export interface WaitAlert {
  /** How long the alert waits for the host's answer. */
  seconds: number
}

export interface PlayerRemoved {
  /** Who was removed from the game for inactivity. */
  player: string
}

export interface GameOver {
  winners: string[]
  scores: Record<string, number>
  /** `abandoned` has no winners: everyone else left before play began. */
  reason: 'board_full' | 'last_player' | 'vote' | 'abandoned'
  board: Board
}

export interface LobbyState {
  status: 'connecting' | 'ready' | 'disconnected'
  /**
   * Why the connection was closed on purpose: by the client because the user
   * was idle, or by the server after removing them from a game for inactivity
   * or after closing their game because its wait alert went unanswered.
   */
  reason?: 'idle' | 'removed' | 'wait_expired'
  games: GameSummary[]
  /** Whether the server can start games against the AI. */
  aiAvailable?: boolean
}

export type ErrorField =
  | 'username'
  | 'color'
  | 'gameName'
  | 'maxPlayers'
  | 'board'
  | 'timer'
  | 'difficulty'

export type ErrorCode =
  | 'invalid_username'
  | 'invalid_color'
  | 'invalid_game_name'
  | 'name_taken'
  | 'invalid_max_players'
  | 'invalid_board'
  | 'invalid_timer'
  | 'invalid_difficulty'
  | 'ai_unavailable'
  | 'game_not_found'
  | 'game_full'
  | 'username_taken'
  | 'color_taken'
  | 'game_in_progress'
  | 'game_not_started'
  | 'game_preparing'
  | 'not_your_turn'
  | 'choice_pending'
  | 'cell_out_of_bounds'
  | 'cell_taken'
  | 'no_choice_pending'
  | 'invalid_choice'
  | 'no_proposals_left'
  | 'vote_pending'
  | 'no_vote_pending'
  | 'already_voted'
  | 'proposer_cannot_vote'
  | 'invalid_vote'
  | 'start_unavailable'
  | 'not_enough_players'
  | 'already_in_game'
  | 'invalid_message'

export interface ServerError {
  field?: ErrorField
  code: ErrorCode
}

export type ServerMessage =
  | { type: 'game_created'; game: GameSummary }
  | { type: 'game_cancelled' }
  | { type: 'game_joined'; game: GameSummary }
  | { type: 'game_left' }
  | { type: 'game_updated'; game: GameSummary }
  | { type: 'game_closed' }
  | { type: 'games_list'; games: GameSummary[]; aiAvailable?: boolean }
  // `game` comes only in a game against the AI, which has no game_created.
  | { type: 'game_started'; state: GameState; game?: GameSummary }
  | { type: 'game_state'; state: GameState }
  | ({ type: 'vote_failed' } & VoteFailed)
  | ({ type: 'turn_timed_out' } & TurnTimedOut)
  | ({ type: 'inactivity_alert' } & InactivityAlert)
  | { type: 'inactivity_cleared' }
  | { type: 'removed_for_inactivity' }
  | ({ type: 'player_removed' } & PlayerRemoved)
  | ({ type: 'wait_alert' } & WaitAlert)
  | { type: 'wait_cleared' }
  | { type: 'wait_expired' }
  | ({ type: 'game_over' } & GameOver)
  | ({ type: 'error' } & ServerError)
