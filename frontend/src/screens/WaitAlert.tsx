import { useEffect, useRef } from 'react'
import type { WaitAlert as Alert } from '../game/types'
import { Countdown } from './Countdown'
import { useCountdown } from './useCountdown'

interface WaitAlertProps {
  /** The alert as the server sent it. */
  alert: Alert
  /** Whether the game has enough players to start now. */
  canStart: boolean
  /** Whether an answer was sent and the server has not replied yet. */
  pending: boolean
  onKeepWaiting: () => void
  onStartNow: () => void
  onCancel: () => void
}

/**
 * Asks the host of a game that is still waiting what to do with it. It looks
 * like the inactivity alert. The server decides when time is up, so the
 * countdown is only approximate and nothing is sent when it reaches 0.
 */
export function WaitAlert({
  alert,
  canStart,
  pending,
  onKeepWaiting,
  onStartNow,
  onCancel,
}: WaitAlertProps) {
  const keepRef = useRef<HTMLButtonElement>(null)
  const msLeft = useCountdown(alert, alert.seconds * 1000, true)
  const secondsLeft = Math.ceil(msLeft / 1000)
  const disabled = pending || secondsLeft <= 0

  useEffect(() => keepRef.current?.focus(), [])

  return (
    <div className="idle-backdrop">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="wait-alert-title"
        aria-describedby="wait-alert-countdown"
        className="card idle-alert"
      >
        <h2 id="wait-alert-title">Your game is still waiting for players</h2>
        <p id="wait-alert-countdown">
          {'Closing in '}
          <Countdown size="seconds">{secondsLeft}</Countdown>
          {' s'}
        </p>
        <div className="actions wait-alert-actions">
          <button
            ref={keepRef}
            type="button"
            className="btn"
            disabled={disabled}
            onClick={onKeepWaiting}
          >
            Keep waiting
          </button>
          {canStart && (
            <button
              type="button"
              className="btn"
              disabled={disabled}
              onClick={onStartNow}
            >
              Start now
            </button>
          )}
          <button
            type="button"
            className="btn-danger"
            disabled={disabled}
            onClick={onCancel}
          >
            Cancel game
          </button>
        </div>
      </div>
    </div>
  )
}
