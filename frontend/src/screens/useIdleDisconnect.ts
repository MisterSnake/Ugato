import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { WARNING_MS, idlePhase } from '../game/idleTimer'

// Often enough for the countdown to change on time.
const TICK_MS = 250

// Pointer movement alone is left out on purpose: it is not a sign of use.
const ACTIVITY_EVENTS = [
  'pointerdown',
  'keydown',
  'touchstart',
  'wheel',
  'scroll',
] as const

// Capture is needed for scroll, which does not bubble from what is scrolled.
const LISTENER_OPTIONS = { capture: true, passive: true } as const

interface IdleDisconnectOptions {
  /** Whether the inactivity period runs. Each time it turns on, a full one starts. */
  enabled: boolean
  /** Called once when the alert runs out without the user staying connected. */
  onExpire: () => void
}

interface IdleDisconnect {
  alertOpen: boolean
  /** Whole seconds left on the alert. */
  secondsLeft: number
  /** Closes the alert and starts a new inactivity period. */
  stayConnected: () => void
}

/**
 * Tracks user input on the page and, while enabled, warns after a period of
 * inactivity and then expires. Input does not count once the alert is open:
 * only `stayConnected` closes it.
 */
export function useIdleDisconnect({
  enabled,
  onExpire,
}: IdleDisconnectOptions): IdleDisconnect {
  const lastActivityRef = useRef(0)
  // The seconds left on the alert while it is open, otherwise null.
  const [alertSeconds, setAlertSeconds] = useState<number | null>(null)
  const expire = useEffectEvent(onExpire)

  useEffect(() => {
    if (!enabled) return
    lastActivityRef.current = Date.now()

    function onActivity() {
      const now = Date.now()
      if (idlePhase(lastActivityRef.current, now).phase === 'idle') {
        lastActivityRef.current = now
      }
    }

    const timer = setInterval(() => {
      const next = idlePhase(lastActivityRef.current, Date.now())
      setAlertSeconds(next.phase === 'warning' ? next.secondsLeft : null)
      if (next.phase === 'expired') {
        clearInterval(timer)
        expire()
      }
    }, TICK_MS)
    for (const type of ACTIVITY_EVENTS) {
      window.addEventListener(type, onActivity, LISTENER_OPTIONS)
    }

    return () => {
      clearInterval(timer)
      for (const type of ACTIVITY_EVENTS) {
        window.removeEventListener(type, onActivity, LISTENER_OPTIONS)
      }
      // The next period starts without the alert of this one.
      setAlertSeconds(null)
    }
  }, [enabled])

  function stayConnected() {
    lastActivityRef.current = Date.now()
    setAlertSeconds(null)
  }

  // Disabling closes the alert on that same render, before the cleanup runs.
  const alertOpen = enabled && alertSeconds !== null
  return {
    alertOpen,
    secondsLeft: alertOpen ? alertSeconds : WARNING_MS / 1000,
    stayConnected,
  }
}
