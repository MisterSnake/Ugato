import type {
  GameOver,
  GameState,
  InactivityAlert,
  Player,
  VoteFailed,
} from '../game/types'

export type Section = 'basics' | 'more'

export type SceneShow =
  | {
      kind: 'game'
      state: GameState
      failedVote?: VoteFailed
      timedOut?: string
      removed?: string
      inactivityAlert?: InactivityAlert
    }
  | { kind: 'winner'; gameOver: GameOver }

/** One moment of a scripted game, shown for `ms` before the next one. */
export interface ScriptStep {
  state: GameState
  /** A few words saying what just happened. */
  caption: string
  ms: number
  /** Who scored a point at this moment, if anyone. */
  scored?: string
}

export interface Scene {
  id: string
  section: Section
  title: string
  text: string
  players: Player[]
  /** The user's own name in the scene. */
  me: string
  show: SceneShow
  /**
   * A game that plays by itself, other players' turns included. The scene then
   * shows each step in turn, ending on `show.state`.
   */
  steps?: ScriptStep[]
  /**
   * Where each candidate U leads when the user confirms it, in the order of the
   * state's candidates. The scene then plays again after a while.
   */
  outcomes?: ScriptStep[]
  /** Hides the controls that do nothing in a guide scene and only confuse. */
  bare?: boolean
  /** Keeps "Propose ending" in a bare scene, when the scene is about it. */
  showPropose?: boolean
}
