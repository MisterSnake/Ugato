import { describe, expect, it } from 'vitest'
import { IDLE_MS, WARNING_MS, idlePhase } from './idleTimer'

// The last activity happened 5000 ms into the page's life.
const LAST_ACTIVITY = 5_000

function phaseAfter(elapsed: number) {
  return idlePhase(LAST_ACTIVITY, LAST_ACTIVITY + elapsed)
}

describe('idlePhase', () => {
  it('waits one minute and then warns for 20 seconds', () => {
    expect(IDLE_MS).toBe(60_000)
    expect(WARNING_MS).toBe(20_000)
  })

  it.each([
    [0, 60_000],
    [1_500, 58_500],
    [59_999, 1],
  ])('is idle %i ms after the last activity', (elapsed, msUntilAlert) => {
    expect(phaseAfter(elapsed)).toEqual({ phase: 'idle', msUntilAlert })
  })

  it.each([
    [60_000, 20],
    [60_001, 20],
    [61_000, 19],
    [61_001, 19],
    [79_000, 1],
    [79_999, 1],
  ])(
    'warns %i ms after the last activity with %i seconds left',
    (elapsed, secondsLeft) => {
      expect(phaseAfter(elapsed)).toEqual({ phase: 'warning', secondsLeft })
    },
  )

  it.each([80_000, 80_001, 5 * 60_000])(
    'has expired %i ms after the last activity',
    (elapsed) => {
      expect(phaseAfter(elapsed)).toEqual({ phase: 'expired' })
    },
  )
})
