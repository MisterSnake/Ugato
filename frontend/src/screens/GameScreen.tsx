import { useEffect, useState } from 'react'
import type {
  Color,
  GameState,
  Player,
  Position,
  VoteFailed,
} from '../game/types'
import { shortName } from '../game/shortName'
import { turnStatus } from '../game/turnStatus'
import { canProposeEnd } from '../game/voteStatus'
import { colorLabel } from './colorLabel'
import { GameBoard } from './GameBoard'
import { ClockIcon, StarIcon } from './icons'
import { PlayerClock } from './PlayerClock'
import { PreparationOverlay } from './PreparationOverlay'
import { TurnText } from './TurnText'
import { VotePanel } from './VotePanel'

interface GameScreenProps {
  state: GameState
  /** Every player of the game, also those who left, with their color. */
  players: Player[]
  /** The user's own name. */
  me: string
  /** A vote that has just failed. */
  failedVote?: VoteFailed
  /** Who has just lost a turn to the clock. */
  timedOut?: string
  /** Who has just been removed for inactivity. */
  removed?: string
  onMark: (row: number, col: number) => void
  onChoose: (index: number) => void
  onPropose: () => void
  onVote: (end: boolean) => void
  /** Declares the user ready during the preparation. */
  onReady: () => void
  onLeave: () => void
}

export function GameScreen({
  state,
  players,
  me,
  failedVote,
  timedOut,
  removed,
  onMark,
  onChoose,
  onPropose,
  onVote,
  onReady,
  onLeave,
}: GameScreenProps) {
  const status = turnStatus(state, me)
  const colorOf = (name: string): Color | undefined =>
    players.find((player) => player.name === name)?.color
  const currentColor = colorOf(state.currentPlayer)

  const canMark = ({ row, col }: Position) =>
    status.isMyTurn &&
    state.phase === 'mark' &&
    !state.vote &&
    !state.board[row][col]
  const [selection, setSelection] = useState<Position | null>(null)
  // A selection that can no longer be marked is not shown.
  const selected = selection && canMark(selection) ? selection : null

  // The server only sends candidates to the player who has to choose.
  const candidates = state.candidates ?? []
  const choiceKey = JSON.stringify(candidates)
  const [shownChoice, setShownChoice] = useState({ key: '', index: 0 })
  // A new choice starts at its first candidate.
  const index = shownChoice.key === choiceKey ? shownChoice.index : 0
  const candidate = candidates[index] ?? null

  function cycle(step: number) {
    const next = (index + step + candidates.length) % candidates.length
    setShownChoice({ key: choiceKey, index: next })
  }

  function mark({ row, col }: Position) {
    setSelection(null)
    onMark(row, col)
  }

  function handleTap(cell: Position, pointerType: string) {
    if (!canMark(cell)) return
    // A click is precise. A finger is not, so it only selects.
    if (pointerType === 'mouse') mark(cell)
    else {
      const again = selected?.row === cell.row && selected.col === cell.col
      setSelection(again ? null : cell)
    }
  }

  useEffect(() => {
    const previous = document.title
    return () => {
      document.title = previous
    }
  }, [])
  useEffect(() => {
    document.title = status.isMyTurn ? 'Your turn! - U Cat' : 'U Cat'
  }, [status.isMyTurn])

  return (
    <main className="game">
      <header
        data-testid="turn-bar"
        className={`turn-bar color-${currentColor}${status.isMyTurn ? ' mine' : ''}`}
      >
        <TurnText
          state={state}
          text={status.text}
          position={
            candidate ? `${index + 1} of ${candidates.length}` : undefined
          }
        />
        <p className="turn-player">
          <span aria-hidden="true" className="swatch" />
          {currentColor &&
            `${state.currentPlayer} (${colorLabel(currentColor)})`}
        </p>
        {selected && (
          <button type="button" className="mark" onClick={() => mark(selected)}>
            Mark
          </button>
        )}
        {candidate && (
          <div className="actions">
            <button type="button" onClick={() => cycle(-1)}>
              Previous
            </button>
            <button type="button" onClick={() => cycle(1)}>
              Next
            </button>
            <button type="button" onClick={() => onChoose(index)}>
              Confirm
            </button>
          </div>
        )}
        {/* Hidden next to "Mark", so a tap meant for it cannot open a vote. */}
        {!selected && (
          <button
            type="button"
            className="btn-ghost"
            disabled={!canProposeEnd(state, me)}
            onClick={onPropose}
          >
            {`Propose ending (${state.endProposalsLeft[me]} left)`}
          </button>
        )}
      </header>

      {state.vote && <VotePanel vote={state.vote} me={me} onVote={onVote} />}
      {failedVote && (
        <p role="status" className="game-notice">
          {`The game goes on (${failedVote.endVotes} to end, ${failedVote.continueVotes} to keep playing)`}
        </p>
      )}

      {timedOut && (
        <p role="status" className="game-notice">
          {`${timedOut === me ? 'You' : timedOut} ran out of time`}
        </p>
      )}

      {removed && (
        <p role="status" className="game-notice">
          {`${removed} was removed for inactivity`}
        </p>
      )}

      <GameBoard
        state={state}
        players={players}
        turnColor={status.isMyTurn ? (currentColor ?? null) : null}
        selected={selected}
        candidate={candidate}
        onTap={handleTap}
      />

      {state.preparation && (
        <PreparationOverlay
          preparation={state.preparation}
          firstPlayer={
            state.turnOrder.find((name) => !state.leftPlayers.includes(name)) ??
            state.currentPlayer
          }
          me={me}
          onReady={onReady}
        />
      )}

      <ol aria-label="Players" className="scores">
        {state.turnOrder.map((name) => {
          // Shortened here only: everywhere else shows the full name. The
          // names of AI players are fixed and short enough, so they stay whole.
          const ai = players.some((player) => player.name === name && player.ai)
          const shown = ai ? name : shortName(name)
          return (
            <li key={name}>
              <span
                aria-hidden="true"
                className={`swatch color-${colorOf(name)}`}
              />
              <span
                className="player-name"
                title={shown === name ? undefined : name}
              >
                {shown}
              </span>{' '}
              <span className={`score color-${colorOf(name)}`}>
                <StarIcon />
                <span className="visually-hidden">score </span>
                {state.scores[name]}
              </span>
              {state.leftPlayers.includes(name) && ' (left)'}
              {state.clocks && (
                <>
                  {' '}
                  <span className="player-clock">
                    <ClockIcon />
                    <span className="visually-hidden">time </span>
                    <PlayerClock
                      state={state}
                      player={name}
                      msLeft={state.clocks[name]}
                    />
                  </span>
                </>
              )}
            </li>
          )
        })}
      </ol>
      <button
        type="button"
        className="leave btn-danger"
        // The server rejects leaving during the preparation.
        disabled={state.preparation !== null}
        onClick={onLeave}
      >
        Leave game
      </button>
    </main>
  )
}
