import { useState } from 'react'
import type { Preparation } from '../game/types'
import { Countdown } from './Countdown'
import { useCountdown } from './useCountdown'

interface PreparationOverlayProps {
  /** The preparation of the latest state. Each state brings a new object. */
  preparation: Preparation
  /** Who has the first turn once play begins. */
  firstPlayer: string
  /** The user's own name. */
  me: string
  onReady: () => void
}

/** The time the players get on the board before play begins. */
export function PreparationOverlay({
  preparation,
  firstPlayer,
  me,
  onReady,
}: PreparationOverlayProps) {
  // Set at once, so the button cannot be pressed twice. It lasts as long as
  // this overlay, which is one preparation.
  const [pressed, setPressed] = useState(false)
  // The server decides when play begins, so this countdown is only approximate.
  const msLeft = useCountdown(preparation, preparation.secondsLeft * 1000, true)

  return (
    <div className="preparation-backdrop">
      <section aria-label="Preparation" className="card preparation">
        <p className="preparation-title">
          {'The game starts in '}
          <Countdown size="seconds">{Math.ceil(msLeft / 1000)}</Countdown>
        </p>
        <p>
          {firstPlayer === me ? 'You play first' : `${firstPlayer} plays first`}
        </p>
        {pressed || preparation.youReady ? (
          <p>Waiting for the others...</p>
        ) : (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setPressed(true)
              onReady()
            }}
          >
            I am ready
          </button>
        )}
        <p>{`${preparation.ready}/${preparation.total} ready`}</p>
      </section>
    </div>
  )
}
