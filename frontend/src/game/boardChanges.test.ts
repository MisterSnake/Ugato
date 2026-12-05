import { describe, expect, it } from 'vitest'
import { emptyBoard } from '../test/gameState'
import { boardChanges } from './boardChanges'
import type { Board, Cell } from './types'

function boardWith(cells: [number, number, Cell][]): Board {
  const board = emptyBoard(6, 5)
  for (const [row, col, cell] of cells) board[row][col] = cell
  return board
}

const ana = (disabled = false): Cell => ({ owner: 'Ana', disabled })

describe('boardChanges', () => {
  it('returns the cell that went from empty to owned as marked', () => {
    const before = boardWith([[0, 0, ana()]])
    const after = boardWith([
      [0, 0, ana()],
      [2, 3, ana()],
    ])

    expect(boardChanges(before, after).marked).toEqual({ row: 2, col: 3 })
  })

  it('returns no marked cell for identical boards', () => {
    const board = boardWith([[1, 1, ana()]])

    expect(boardChanges(board, boardWith([[1, 1, ana()]])).marked).toBeNull()
  })

  // The 5 cells of a U opening upwards. (0, 2) is the cell that completes it.
  const u: [number, number][] = [
    [0, 0],
    [1, 0],
    [1, 1],
    [1, 2],
    [0, 2],
  ]
  const owned = (disabled: boolean, extra: [number, number, Cell][] = []) =>
    boardWith([
      ...u.map(([row, col]): [number, number, Cell] => [row, col, ana(disabled)]),
      ...extra,
    ])

  it('returns the cells disabled by a mark that scores a U at once', () => {
    const before = boardWith(
      u.slice(0, 4).map(([row, col]) => [row, col, ana()]),
    )
    const after = owned(true)

    const changes = boardChanges(before, after)

    expect(changes.marked).toEqual({ row: 0, col: 2 })
    expect(changes.scored).toHaveLength(5)
    expect(changes.scored).toEqual(
      expect.arrayContaining(u.map(([row, col]) => ({ row, col }))),
    )
  })

  it('returns the cells of a U chosen later, without a mark', () => {
    const changes = boardChanges(owned(false), owned(true))

    expect(changes.marked).toBeNull()
    expect(changes.scored).toHaveLength(5)
    expect(changes.scored).toEqual(
      expect.arrayContaining(u.map(([row, col]) => ({ row, col }))),
    )
  })

  it('returns no scored cells when nothing is disabled, as when a player leaves', () => {
    const before = owned(false, [[4, 4, { owner: 'Luis', disabled: false }]])
    const after = owned(false, [[4, 4, { owner: 'Luis', disabled: false }]])

    expect(boardChanges(before, after).scored).toEqual([])
  })

  it('does not return cells that were already disabled', () => {
    expect(boardChanges(owned(true), owned(true)).scored).toEqual([])
  })
})
