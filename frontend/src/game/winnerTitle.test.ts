import { describe, expect, it } from 'vitest'
import { winnerTitle } from './winnerTitle'

describe('winnerTitle', () => {
  it.each([
    [['Ana'], 'You win!'],
    [['Esteban'], 'Esteban wins!'],
    [['Esteban', 'Ana'], 'Draw between Esteban and Ana'],
    [['Esteban', 'Ana', 'Luis'], 'Draw between Esteban, Ana and Luis'],
  ])('tells Ana about the winners %o', (winners, title) => {
    expect(winnerTitle({ winners, reason: 'board_full' }, 'Ana')).toEqual({
      title,
    })
  })

  it('says that everyone else left', () => {
    const over = { winners: ['Ana'], reason: 'last_player' as const }

    expect(winnerTitle(over, 'Ana')).toEqual({
      title: 'You win!',
      detail: 'Everyone else left.',
    })
  })
})

describe('winnerTitle of an abandoned game', () => {
  it('names no winner and says everyone else left before the start', () => {
    expect(winnerTitle({ winners: [], reason: 'abandoned' }, 'Ana')).toEqual({
      title: 'No winner',
      detail: 'Everyone else left before the game started.',
    })
  })
})

describe('winnerTitle after a vote', () => {
  it.each([
    [['Esteban'], 'Esteban wins!'],
    [['Ana'], 'You win!'],
    [['Esteban', 'Ana'], 'Draw between Esteban and Ana'],
  ])('keeps the title for the winners %o and says why', (winners, title) => {
    expect(winnerTitle({ winners, reason: 'vote' }, 'Ana')).toEqual({
      title,
      detail: 'The players voted to end the game.',
    })
  })
})
