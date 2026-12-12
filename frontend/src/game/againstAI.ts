import type { GameSummary } from './types'

/**
 * Whether a game is against the AI: its players are one user and one or more
 * AI players. Mirrors `is_against_ai` in backend/app/games/lobby.py; the summary
 * of a game in progress lists only the players still in it.
 */
export function isAgainstAI(game: GameSummary): boolean {
  const users = game.players.filter((player) => !player.ai).length
  return users === 1 && game.players.length > 1
}
