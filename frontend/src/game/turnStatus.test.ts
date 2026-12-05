import { describe, expect, it } from 'vitest'
import { makeState } from '../test/gameState'
import { turnStatus } from './turnStatus'

describe('turnStatus', () => {
  it.each([
    ['mark', 'Esteban', "Ana's turn", false],
    ['mark', 'Ana', 'Your turn!', true],
    ['choose', 'Ana', 'Choose your U', true],
    ['choose', 'Esteban', 'Ana is choosing a U', false],
  ] as const)(
    'in the %s phase of Ana, tells %s "%s"',
    (phase, me, text, isMyTurn) => {
      expect(turnStatus(makeState({ phase }), me)).toEqual({ text, isMyTurn })
    },
  )

  it.each([
    ['Ana', 'Choose a U'],
    ['Esteban', 'Ana is choosing a U'],
  ])('with a choose clock, tells %s "%s"', (me, text) => {
    const state = makeState({ phase: 'choose', chooseMsLeft: 5_000 })

    expect(turnStatus(state, me).text).toBe(text)
  })

  it.each(['Ana', 'Esteban'])(
    'during the preparation, tells %s to get ready, not whose turn it is',
    (me) => {
      const state = makeState({
        preparation: { secondsLeft: 30, ready: 0, total: 2, youReady: false },
      })

      expect(turnStatus(state, me)).toEqual({
        text: 'Get ready',
        isMyTurn: false,
      })
    },
  )
})
