import { useEffect, useRef } from 'react'

interface IdleAlertProps {
  /** Whole seconds left before the user is cut off. */
  secondsLeft: number
  onStay: () => void
  title?: string
  /** The countdown line for the seconds left. */
  countdown?: (secondsLeft: number) => string
  buttonLabel?: string
}

const disconnectingIn = (secondsLeft: number) =>
  `Disconnecting in ${secondsLeft} s`

/**
 * Warns an inactive user that they are about to be cut off: by default,
 * disconnected. Only its button keeps them in: the screen behind it is made
 * inert by its owner.
 */
export function IdleAlert({
  secondsLeft,
  onStay,
  title = "You'll be disconnected for inactivity",
  countdown = disconnectingIn,
  buttonLabel = 'Stay connected',
}: IdleAlertProps) {
  const stayRef = useRef<HTMLButtonElement>(null)

  useEffect(() => stayRef.current?.focus(), [])

  return (
    <div className="idle-backdrop">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="idle-alert-title"
        aria-describedby="idle-alert-countdown"
        className="card idle-alert"
      >
        <h2 id="idle-alert-title">{title}</h2>
        <p id="idle-alert-countdown">{countdown(secondsLeft)}</p>
        <button ref={stayRef} type="button" className="btn" onClick={onStay}>
          {buttonLabel}
        </button>
      </div>
    </div>
  )
}
