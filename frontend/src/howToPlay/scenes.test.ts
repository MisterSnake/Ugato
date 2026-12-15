import { describe, expect, it } from 'vitest'
import type { GameState } from '../game/types'
import { sceneLifetimeMs } from './sceneLifetime'
import { SCENES } from './scenes'
import type { Scene } from './types'

const byTitle = (title: string): Scene => {
  const scene = SCENES.find((candidate) => candidate.title === title)
  if (!scene) throw new Error(`No scene "${title}"`)
  return scene
}

function gameOf(scene: Scene): GameState {
  if (scene.show.kind !== 'game') throw new Error(`${scene.title} is no game`)
  return scene.show.state
}

describe('the scene catalog', () => {
  it('lists the scenes in their two sections', () => {
    expect(SCENES.map(({ section, title }) => [section, title])).toEqual([
      ['basics', 'A game in action'],
      ['basics', 'Choosing between Us'],
      ['basics', 'Winning'],
      ['more', 'Getting ready'],
      ['more', 'Voting to end'],
      ['more', 'Clocks'],
      ['more', 'Leaving and inactivity'],
    ])
  })

  it('keeps every text short', () => {
    expect(new Set(SCENES.map(({ id }) => id)).size).toBe(SCENES.length)
    for (const scene of SCENES) {
      expect(scene.text.length).toBeGreaterThan(10)
      expect(scene.text.length).toBeLessThanOrEqual(90)
    }
  })
})

describe('the simulated game', () => {
  const scene = byTitle('A game in action')
  const steps = scene.steps!

  it('starts on an empty board on the turn of the user', () => {
    const [first] = steps
    expect(first.state.currentPlayer).toBe('You')
    expect(first.state.board.flat().every((cell) => cell === null)).toBe(true)
  })

  it('plays the turns of the other players too', () => {
    const marked = steps.slice(1).map((step) => {
      const { row, col } = step.state.lastMove!
      return step.state.board[row][col]!.owner
    })
    expect(new Set(marked)).toEqual(new Set(['You', 'Ana', 'Luis']))
    for (let i = 1; i < steps.length; i++) {
      // Every step is one move after the one before it.
      const before = steps[i - 1].state.board.flat().filter(Boolean).length
      const after = steps[i].state.board.flat().filter(Boolean).length
      expect(after).toBe(before + 1)
    }
  })

  it('passes the turn in turn order', () => {
    steps.slice(1).forEach(({ state }) => {
      const { row, col } = state.lastMove!
      const by = state.board[row][col]!.owner
      const order = state.turnOrder
      expect(state.currentPlayer).toBe(order[(order.indexOf(by) + 1) % order.length])
    })
  })

  it('scores a U for the user, and later one for Luis, who is green', () => {
    const scoring = steps.filter((step) => step.scored)
    expect(scoring.map((step) => step.scored)).toEqual(['You', 'Luis'])
    expect(scoring[1]).toBe(steps.at(-1))
    expect(scene.players.find((p) => p.name === 'Luis')?.color).toBe('green')
    const { state } = steps.at(-1)!
    expect(state.scores).toEqual({ You: 1, Ana: 0, Luis: 1 })
    expect(state.board.flat().filter((cell) => cell?.disabled)).toHaveLength(10)
    expect(steps.at(-2)!.state.scores.Luis).toBe(0)
  })

  it('lasts less than a minute before it plays again', () => {
    const total = steps.reduce((sum, step) => sum + step.ms, 0)
    expect(total).toBeLessThanOrEqual(60_000)
  })

  it('goes on after the first U, with more turns', () => {
    const first = steps.indexOf(steps.find((step) => step.scored)!)
    expect(steps.length - first).toBeGreaterThan(4)
  })

  it('shows the two Us in different directions', () => {
    const { board } = steps.at(-1)!.state
    const disabledOf = (name: string) =>
      board.flatMap((cells, row) =>
        cells.flatMap((cell, col) =>
          cell?.owner === name && cell.disabled ? [{ row, col }] : [],
        ),
      )
    // A U opening up has its row of 3 at the bottom, one opening left has its
    // column of 3 on the right.
    const you = disabledOf('You')
    const luis = disabledOf('Luis')
    expect(new Set(you.map((cell) => cell.col)).size).toBe(3)
    expect(new Set(you.map((cell) => cell.row)).size).toBe(2)
    expect(new Set(luis.map((cell) => cell.col)).size).toBe(2)
    expect(new Set(luis.map((cell) => cell.row)).size).toBe(3)
  })

  it('ends on the state the scene shows and uses short captions', () => {
    expect(scene.show.kind === 'game' && scene.show.state).toBe(steps.at(-1)!.state)
    for (const step of steps) expect(step.caption.length).toBeLessThanOrEqual(30)
  })
})

describe('the Basics scenes', () => {
  it('offers two candidate Us in the choose phase', () => {
    const state = gameOf(byTitle('Choosing between Us'))
    expect(state.phase).toBe('choose')
    expect(state.currentPlayer).toBe('You')
    expect(state.candidates).toHaveLength(2)
  })

  it('scores the confirmed U, whichever it is', () => {
    const scene = byTitle('Choosing between Us')
    const { candidates } = gameOf(scene)
    expect(scene.outcomes).toHaveLength(candidates!.length)
    scene.outcomes!.forEach(({ state, scored }, index) => {
      expect(scored).toBe('You')
      expect(state.scores.You).toBe(1)
      const disabled = state.board.flatMap((cells, row) =>
        cells.flatMap((cell, col) => (cell?.disabled ? [{ row, col }] : [])),
      )
      expect(disabled).toEqual(
        expect.arrayContaining(candidates![index]),
      )
      expect(disabled).toHaveLength(5)
    })
  })

  it('ends with the user winning a full board', () => {
    const { show } = byTitle('Winning')
    if (show.kind !== 'winner') throw new Error('expected a winner scene')
    expect(show.gameOver.reason).toBe('board_full')
    expect(show.gameOver.winners).toEqual(['You'])
    expect(show.gameOver.board.flat().every((cell) => cell !== null)).toBe(true)
    const { scores } = show.gameOver
    expect(scores.You).toBeGreaterThan(scores.Ana)
    expect(scores.You).toBeGreaterThan(scores.Luis)
  })
})

describe('the More rules scenes', () => {
  it('prepares the game', () => {
    expect(gameOf(byTitle('Getting ready')).preparation).not.toBeNull()
  })

  it('shows an open vote of another player', () => {
    const { vote } = gameOf(byTitle('Voting to end'))
    expect(vote?.proposer).toBe('Ana')
    expect(vote?.yourVote).toBeNull()
  })

  it('runs the clock of the user and tells who ran out of time', () => {
    const scene = byTitle('Clocks')
    const state = gameOf(scene)
    expect(state.clocks).not.toBeNull()
    expect(state.currentPlayer).toBe('You')
    expect(state.timer).not.toBe('none')
    if (scene.show.kind !== 'game') throw new Error('expected a game scene')
    expect(scene.show.timedOut).toBe('Luis')
  })

  it('shows a player who left, a removal and the inactivity alert', () => {
    const scene = byTitle('Leaving and inactivity')
    const state = gameOf(scene)
    if (scene.show.kind !== 'game') throw new Error('expected a game scene')
    expect(state.leftPlayers.length).toBeGreaterThan(0)
    expect(scene.show.removed).toBe(state.leftPlayers[0])
    expect(scene.show.inactivityAlert).toBeDefined()
  })
})

describe('every scene', () => {
  it.each(SCENES.map((scene) => [scene.title, scene] as const))(
    '%s agrees with the rules of the game',
    (_title, scene) => {
      const states =
        scene.show.kind === 'game'
          ? [
              scene.show.state,
              ...(scene.steps ?? []).map((step) => step.state),
              ...(scene.outcomes ?? []).map((step) => step.state),
            ]
          : []
      for (const state of states) {
        for (const name of state.turnOrder) {
          const disabled = state.board
            .flat()
            .filter((cell) => cell?.owner === name && cell.disabled)
          expect(disabled).toHaveLength(state.scores[name] * 5)
        }
        for (const candidate of state.candidates ?? []) {
          expect(candidate).toContainEqual(state.lastMove)
        }
        expect(state.leftPlayers).not.toContain(state.currentPlayer)
        expect(state.turnOrder).toContain(scene.me)
      }
      const lifetime = sceneLifetimeMs(scene)
      expect(lifetime === null || lifetime <= 60_000).toBe(true)
    },
  )
})
