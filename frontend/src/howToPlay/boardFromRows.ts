import type { Board, Cell } from '../game/types'

/**
 * Builds a board from text rows. `.` is an empty cell, an uppercase letter is a
 * taken cell of the owner it maps to, and a lowercase one is a taken and
 * disabled cell of that owner.
 */
export function boardFromRows(
  rows: string[],
  owners: Record<string, string>,
): Board {
  const width = rows[0]?.length ?? 0
  return rows.map((row, index) => {
    if (row.length !== width) {
      throw new Error(
        `Row ${index + 1} has ${row.length} cells, but the first row has ${width}`,
      )
    }
    return [...row].map((letter): Cell => {
      if (letter === '.') return null
      const owner = owners[letter.toUpperCase()]
      if (!owner) throw new Error(`No owner for "${letter}" in row ${index + 1}`)
      return { owner, disabled: letter !== letter.toUpperCase() }
    })
  })
}
