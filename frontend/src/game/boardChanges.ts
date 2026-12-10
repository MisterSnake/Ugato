import type { Board, Position } from './types'

export interface BoardChanges {
  /** The cell that went from empty to owned, if any. */
  marked: Position | null
  /** The cells of the U just scored: those that went from enabled to disabled. */
  scored: Position[]
}

/** What a move changed between two consecutive boards of the same game. */
export function boardChanges(before: Board, after: Board): BoardChanges {
  let marked: Position | null = null
  const scored: Position[] = []
  after.forEach((cells, row) =>
    cells.forEach((cell, col) => {
      const was = before[row][col]
      if (cell && !was) marked = { row, col }
      if (cell?.disabled && !was?.disabled) scored.push({ row, col })
    }),
  )
  return { marked, scored }
}
