import { isClockRunning } from '../game/clock'
import type { Scene } from './types'

/**
 * How long the shortest countdown a scene shows lasts, in milliseconds. Then the
 * scene restarts. `null` when no countdown runs.
 */
export function sceneLifetimeMs(scene: Scene): number | null {
  if (scene.show.kind !== 'game') return null
  const { state, inactivityAlert } = scene.show
  const lifetimes: number[] = []
  const clock = state.clocks?.[state.currentPlayer]
  if (clock !== undefined && isClockRunning(state, state.currentPlayer)) {
    lifetimes.push(clock)
  }
  if (state.vote) lifetimes.push(state.vote.secondsLeft * 1000)
  if (state.preparation) lifetimes.push(state.preparation.secondsLeft * 1000)
  if (inactivityAlert) lifetimes.push(inactivityAlert.seconds * 1000)
  return lifetimes.length > 0 ? Math.min(...lifetimes) : null
}
