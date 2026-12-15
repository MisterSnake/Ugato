import { describe, expect, it } from 'vitest'
import { makeState } from '../test/gameState'
import { sceneLifetimeMs } from './sceneLifetime'
import type { Scene } from './types'

function sceneOf(
  state: Parameters<typeof makeState>[0],
  extra: { inactivityAlert?: { seconds: number } } = {},
): Scene {
  return {
    id: 'test',
    section: 'basics',
    title: 'Test',
    text: '',
    players: [],
    me: 'You',
    show: { kind: 'game', state: makeState(state), ...extra },
  }
}

describe('sceneLifetimeMs', () => {
  it('is null when nothing runs', () => {
    expect(sceneLifetimeMs(sceneOf({}))).toBeNull()
  })

  it('is the running clock of the current player', () => {
    const scene = sceneOf({
      currentPlayer: 'You',
      timer: 'normal',
      clocks: { You: 25_000, Ana: 10_000 },
    })
    expect(sceneLifetimeMs(scene)).toBe(25_000)
  })

  it('ignores a clock that is shown but not running', () => {
    const scene = sceneOf({
      currentPlayer: 'Ana',
      turnOrder: ['You', 'Ana'],
      timer: 'normal',
      clocks: { You: 5_000, Ana: 25_000 },
    })
    // Ana's clock runs, not the user's.
    expect(sceneLifetimeMs(scene)).toBe(25_000)
    const frozen = sceneOf({ timer: 'normal', phase: 'choose', clocks: { Ana: 9_000 } })
    expect(sceneLifetimeMs(frozen)).toBeNull()
  })

  it('is the vote countdown', () => {
    const vote = {
      proposer: 'Ana',
      voted: 1,
      total: 3,
      secondsLeft: 30,
      yourVote: null,
    }
    expect(sceneLifetimeMs(sceneOf({ vote }))).toBe(30_000)
  })

  it('is the preparation countdown', () => {
    const preparation = { secondsLeft: 20, ready: 1, total: 3, youReady: false }
    expect(sceneLifetimeMs(sceneOf({ preparation }))).toBe(20_000)
  })

  it('is the inactivity alert countdown', () => {
    expect(sceneLifetimeMs(sceneOf({}, { inactivityAlert: { seconds: 20 } }))).toBe(
      20_000,
    )
  })

  it('is the shortest of several countdowns', () => {
    const scene = sceneOf(
      {
        currentPlayer: 'You',
        timer: 'normal',
        clocks: { You: 40_000 },
      },
      { inactivityAlert: { seconds: 20 } },
    )
    expect(sceneLifetimeMs(scene)).toBe(20_000)
  })

  it('is null for a winner scene', () => {
    const scene: Scene = {
      ...sceneOf({}),
      show: {
        kind: 'winner',
        gameOver: { winners: ['You'], scores: {}, reason: 'board_full', board: [] },
      },
    }
    expect(sceneLifetimeMs(scene)).toBeNull()
  })
})
