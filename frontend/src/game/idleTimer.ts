/** How long the user can be inactive before the alert appears. */
export const IDLE_MS = 60_000
/** How long the alert gives the user to stay connected. */
export const WARNING_MS = 20_000

export type IdlePhase =
  | { phase: 'idle'; msUntilAlert: number }
  /** `secondsLeft` is in whole seconds, rounded up. */
  | { phase: 'warning'; secondsLeft: number }
  | { phase: 'expired' }

/**
 * Where the inactivity period stands at `now`. Both times are in milliseconds,
 * on the same clock. It compares times instead of counting ticks, so a hidden
 * tab whose timers were throttled still sees the right phase when it wakes up.
 */
export function idlePhase(lastActivity: number, now: number): IdlePhase {
  const elapsed = now - lastActivity
  if (elapsed < IDLE_MS) {
    return { phase: 'idle', msUntilAlert: IDLE_MS - elapsed }
  }
  const warningMsLeft = IDLE_MS + WARNING_MS - elapsed
  if (warningMsLeft > 0) {
    return { phase: 'warning', secondsLeft: Math.ceil(warningMsLeft / 1000) }
  }
  return { phase: 'expired' }
}
