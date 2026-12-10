import { act, render } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Cell, GameState, Player } from '../game/types'
import { emptyBoard, makeState } from '../test/gameState'
import { GameBoard } from './GameBoard'

const players: Player[] = [
  { name: 'Esteban', color: 'red' },
  { name: 'Ana', color: 'blue' },
]

type Props = ComponentProps<typeof GameBoard>

function renderBoard(first: Partial<GameState>) {
  const props: Props = {
    state: makeState(first),
    players,
    turnColor: null,
    selected: null,
    candidate: null,
    onTap: vi.fn(),
  }
  const view = render(<GameBoard {...props} />)
  const update = (next: Partial<GameState>) =>
    view.rerender(<GameBoard {...props} state={makeState(next)} />)
  return { ...view, update }
}

function boardWith(cells: [number, number, Cell][]) {
  const board = emptyBoard(12, 10)
  for (const [row, col, cell] of cells) board[row][col] = cell
  return board
}

function cellAt(row: number, col: number): HTMLElement {
  const cell = document.querySelector<HTMLElement>(
    `[data-row="${row}"][data-col="${col}"]`,
  )
  if (!cell) throw new Error(`No cell at ${row}, ${col}`)
  return cell
}

const animatedCells = () => [
  ...document.querySelectorAll<HTMLElement>('.anim-mark, .anim-u'),
]

const advance = (ms: number) => act(() => vi.advanceTimersByTime(ms))

const ana = (disabled = false): Cell => ({ owner: 'Ana', disabled })

// The 5 cells of a U opening upwards. (0, 2) is the cell that completes it.
const U: [number, number][] = [
  [0, 0],
  [1, 0],
  [1, 1],
  [1, 2],
  [0, 2],
]

/** A board with the U owned by Ana, plus other cells. */
const withU = (disabled: boolean, extra: [number, number, Cell][] = []) =>
  boardWith([
    ...U.map(([row, col]): [number, number, Cell] => [row, col, ana(disabled)]),
    ...extra,
  ])

const uCells = () => U.map(([row, col]) => cellAt(row, col))

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('GameBoard mark animation', () => {
  it('animates a new mark for 2 seconds', () => {
    const { update } = renderBoard({})

    update({
      board: boardWith([[2, 3, { owner: 'Ana', disabled: false }]]),
      lastMove: { row: 2, col: 3 },
    })

    expect(cellAt(2, 3)).toHaveClass('anim-mark')
    expect(animatedCells()).toEqual([cellAt(2, 3)])

    advance(1999)
    expect(cellAt(2, 3)).toHaveClass('anim-mark')

    advance(1)
    expect(animatedCells()).toEqual([])
  })

  it('animates nothing on the first board shown', () => {
    const disabled = { owner: 'Ana', disabled: true }
    renderBoard({
      board: boardWith([
        [0, 0, disabled],
        [1, 0, disabled],
        [1, 1, disabled],
        [1, 2, disabled],
        [0, 2, disabled],
        [4, 4, { owner: 'Esteban', disabled: false }],
      ]),
      lastMove: { row: 4, col: 4 },
    })

    expect(cellAt(4, 4)).toHaveClass('last-move')
    expect(animatedCells()).toEqual([])
  })
})

describe('GameBoard U animation', () => {
  it('animates the 5 cells of a scored U for 3 seconds', () => {
    const { update } = renderBoard({ board: withU(false) })

    update({ board: withU(true) })

    for (const cell of uCells()) expect(cell).toHaveClass('anim-u')
    expect(animatedCells()).toHaveLength(5)

    advance(2999)
    expect(animatedCells()).toHaveLength(5)

    advance(1)
    expect(animatedCells()).toEqual([])
  })
})

describe('GameBoard U replaces mark', () => {
  // Every U cell but the one that completes it.
  const almostU = () =>
    boardWith(U.slice(0, 4).map(([row, col]) => [row, col, ana()]))

  it('gives the marked cell only the U animation when the mark scores at once', () => {
    const { update } = renderBoard({ board: almostU() })

    update({ board: withU(true), lastMove: { row: 0, col: 2 } })

    expect(cellAt(0, 2)).toHaveClass('anim-u')
    expect(cellAt(0, 2)).not.toHaveClass('anim-mark')
    expect(animatedCells()).toHaveLength(5)
  })

  it('switches a playing mark animation to the U animation when the chosen U has it', () => {
    const { update } = renderBoard({ board: almostU() })

    update({
      board: withU(false),
      lastMove: { row: 0, col: 2 },
      phase: 'choose',
    })
    expect(cellAt(0, 2)).toHaveClass('anim-mark')

    advance(1000)
    update({ board: withU(true), lastMove: { row: 0, col: 2 } })

    expect(cellAt(0, 2)).toHaveClass('anim-u')
    expect(cellAt(0, 2)).not.toHaveClass('anim-mark')

    // Past the end the mark animation would have had.
    advance(1500)
    expect(cellAt(0, 2)).toHaveClass('anim-u')

    advance(1500)
    expect(animatedCells()).toEqual([])
  })
})

describe('GameBoard with several candidate Us', () => {
  // A second candidate that shares only the marked cell (0, 2) with U.
  const OTHER: [number, number][] = [
    [0, 2],
    [0, 3],
    [0, 4],
    [1, 4],
    [2, 4],
  ]
  const owned = (cells: [number, number][], disabled: boolean) =>
    cells.map(([row, col]): [number, number, Cell] => [row, col, ana(disabled)])

  it('animates no U while choosing, then only the chosen one', () => {
    const before = boardWith([
      ...owned(U.slice(0, 4), false),
      ...owned(OTHER.slice(1), false),
    ])
    const { update } = renderBoard({ board: before })

    const marked = boardWith([...owned(U, false), ...owned(OTHER, false)])
    update({ board: marked, lastMove: { row: 0, col: 2 }, phase: 'choose' })

    expect(document.querySelectorAll('.anim-u')).toHaveLength(0)
    expect(animatedCells()).toEqual([cellAt(0, 2)])

    update({
      board: boardWith([...owned(OTHER, false), ...owned(U, true)]),
      lastMove: { row: 0, col: 2 },
    })

    for (const cell of uCells()) expect(cell).toHaveClass('anim-u')
    expect(animatedCells()).toHaveLength(5)
    for (const [row, col] of OTHER.slice(1)) {
      expect(cellAt(row, col)).not.toHaveClass('anim-u')
    }
  })
})

describe('GameBoard animations run to their end', () => {
  it('keeps a U animation playing when another move arrives', () => {
    const { update } = renderBoard({ board: withU(false) })
    update({ board: withU(true) })

    advance(1000)
    const esteban: Cell = { owner: 'Esteban', disabled: false }
    update({ board: withU(true, [[5, 5, esteban]]), lastMove: { row: 5, col: 5 } })

    for (const cell of uCells()) expect(cell).toHaveClass('anim-u')
    expect(cellAt(5, 5)).toHaveClass('anim-mark')

    // 3 seconds after the U started, not after the mark: both end together.
    advance(1999)
    for (const cell of uCells()) expect(cell).toHaveClass('anim-u')
    expect(cellAt(5, 5)).toHaveClass('anim-mark')

    advance(1)
    expect(animatedCells()).toEqual([])
  })
})

describe('GameBoard closing', () => {
  it('stops every animation when the board is unmounted', () => {
    const warn = vi.spyOn(console, 'error').mockImplementation(() => {})
    const { update, unmount } = renderBoard({ board: withU(false) })
    update({ board: withU(true) })
    expect(vi.getTimerCount()).toBeGreaterThan(0)

    unmount()

    expect(vi.getTimerCount()).toBe(0)
    advance(3000)
    expect(warn).not.toHaveBeenCalled()
    warn.mockRestore()
  })
})

describe('GameBoard animated cell classes', () => {
  it('keeps the color and last-move classes on an animated cell', () => {
    const { update } = renderBoard({})

    update({
      board: boardWith([[2, 3, { owner: 'Esteban', disabled: false }]]),
      lastMove: { row: 2, col: 3 },
    })
    expect(cellAt(2, 3)).toHaveClass('color-red', 'last-move', 'anim-mark')

    update({ board: withU(false) })
    update({ board: withU(true) })
    for (const cell of uCells()) expect(cell).toHaveClass('color-blue', 'anim-u')
  })
})
