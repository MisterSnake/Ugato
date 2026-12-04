import type { InactivityAlert as Alert } from '../game/types'
import { IdleAlert } from './IdleAlert'
import { useCountdown } from './useCountdown'

interface InactivityAlertProps {
  /** The alert as the server sent it. */
  alert: Alert
  onAnswer: () => void
}

const removingIn = (secondsLeft: number) => `Removing in ${secondsLeft} s`

/**
 * Warns a player that the server is about to remove them from the game. The
 * server decides when time is up, so the countdown is only approximate.
 */
export function InactivityAlert({ alert, onAnswer }: InactivityAlertProps) {
  const msLeft = useCountdown(alert, alert.seconds * 1000, true)
  return (
    <IdleAlert
      secondsLeft={Math.ceil(msLeft / 1000)}
      onStay={onAnswer}
      title="You'll be removed from the game for inactivity"
      countdown={removingIn}
      buttonLabel="I'm here"
    />
  )
}
