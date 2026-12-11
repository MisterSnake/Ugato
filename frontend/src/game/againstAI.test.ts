import { describe, expect, it } from 'vitest'
import { isAgainstAI } from './againstAI'
import type { GameSummary, Player } from './types'

function gameWith(...players: Player[]): GameSummary {
  return {
    name: 'x',
    maxPlayers: players.length,
    boardWidth: 8,
    boardHeight: 8,
    timer: 'none',
    status: 'playing',
    players,
  }
}

const esteban: Player = { name: 'Esteban', color: 'red', ai: false }
const ana: Player = { name: 'Ana', color: 'green', ai: false }
const ai = (name: string): Player => ({ name, color: 'blue', ai: true })

describe('isAgainstAI', () => {
  it('holds for one user and one AI', () => {
    expect(isAgainstAI(gameWith(esteban, ai('AI (Hard)')))).toBe(true)
  })

  it('holds for one user and several AIs', () => {
    expect(isAgainstAI(gameWith(esteban, ai('AI 1'), ai('AI 2')))).toBe(true)
  })

  it('does not hold for several users with an AI', () => {
    expect(isAgainstAI(gameWith(esteban, ana, ai('AI (Hard)')))).toBe(false)
  })

  it('does not hold for users only, or a user alone', () => {
    expect(isAgainstAI(gameWith(esteban, ana))).toBe(false)
    expect(isAgainstAI(gameWith(esteban))).toBe(false)
  })
})
