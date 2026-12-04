import { useEffect, useState } from 'react'
import { clockCountdown } from '../game/clock'

// Often enough for the tenths to be seen changing.
const TICK_MS = 100

/**
 * What a clock sent in `source` shows now, counting from when it arrived. The
 * server decides when time is up, so this is only approximate. It only keeps an
 * interval, and so re-renders its component, while the clock runs.
 */
export function useCountdown(
  /** What carried `msLeft`, such as the latest state. Each one that arrives is
   * a new object, which restarts the count. */
  source: object,
  msLeft: number,
  running: boolean,
): number {
  const [tick, setTick] = useState({ source, msLeft })

  useEffect(() => {
    if (!running) return
    const receivedAt = Date.now()
    const timer = setInterval(() => {
      const shown = clockCountdown(msLeft, receivedAt, Date.now(), true)
      setTick({ source, msLeft: shown })
    }, TICK_MS)
    return () => clearInterval(timer)
  }, [source, msLeft, running])

  // A new source shows its own time until its first tick.
  return running && tick.source === source ? tick.msLeft : msLeft
}
