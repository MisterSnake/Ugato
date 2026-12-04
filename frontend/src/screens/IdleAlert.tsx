import { useEffect, useRef } from 'react'

interface IdleAlertProps {
  /** Whole seconds left before the client disconnects. */
  secondsLeft: number
  onStay: () => void
}

/**
 * Warns an inactive user that they are about to be disconnected. Only its
 * button keeps the connection: the screen behind it is made inert by its owner.
 */
export function IdleAlert({ secondsLeft, onStay }: IdleAlertProps) {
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
        <h2 id="idle-alert-title">You'll be disconnected for inactivity</h2>
        <p id="idle-alert-countdown">{`Disconnecting in ${secondsLeft} s`}</p>
        <button ref={stayRef} type="button" className="btn" onClick={onStay}>
          Stay connected
        </button>
      </div>
    </div>
  )
}
