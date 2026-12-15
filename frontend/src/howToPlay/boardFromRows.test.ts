import { describe, expect, it } from 'vitest'
import { boardFromRows } from './boardFromRows'

const owners = { A: 'You', B: 'Ana' }

describe('boardFromRows', () => {
  it('leaves a dot empty', () => {
    expect(boardFromRows(['..'], owners)).toEqual([[null, null]])
  })

  it('maps an uppercase letter to a taken cell of its owner', () => {
    expect(boardFromRows(['AB'], owners)).toEqual([
      [
        { owner: 'You', disabled: false },
        { owner: 'Ana', disabled: false },
      ],
    ])
  })

  it('maps a lowercase letter to a disabled cell of its owner', () => {
    expect(boardFromRows(['a'], owners)).toEqual([
      [{ owner: 'You', disabled: true }],
    ])
  })

  it('builds one board row per text row', () => {
    const board = boardFromRows(['A.', '.b'], owners)
    expect(board).toHaveLength(2)
    expect(board[1][1]).toEqual({ owner: 'Ana', disabled: true })
  })

  it('rejects rows of unequal length and names the wrong row', () => {
    expect(() => boardFromRows(['..', '...'], owners)).toThrow(/row 2/i)
  })

  it('rejects a letter that has no owner', () => {
    expect(() => boardFromRows(['C'], owners)).toThrow(/"C"/)
  })
})
