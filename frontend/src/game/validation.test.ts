import { describe, expect, it } from 'vitest'
import {
  DIFFICULTY_LABELS,
  TIMER_LABELS,
  aiName,
  validateAIDraft,
  validateDraft,
  validateJoinDraft,
} from './validation'
import type { AIGameDraft, CreateGameDraft } from './validation'

const validDraft: CreateGameDraft = {
  username: 'Esteban',
  color: 'red',
  gameName: 'Partida 1',
  maxPlayers: 2,
  boardWidth: 12,
  boardHeight: 10,
  timer: 'none',
}

function validate(overrides: Partial<CreateGameDraft>) {
  return validateDraft({ ...validDraft, ...overrides })
}

describe('validateDraft', () => {
  it('returns the typed request with trimmed names', () => {
    expect(validate({ username: '  Esteban  ', gameName: ' Partida 1 ' })).toEqual({
      request: validDraft,
    })
  })

  it.each(['Ana', 'a'.repeat(20), 'Ñandú', '𝒜'.repeat(20)])(
    'accepts the name %j',
    (name) => {
      expect(validate({ username: name, gameName: name })).toHaveProperty('request')
    },
  )

  it.each(['Al', '   ', 'a'.repeat(21), 'Est\neban', 'Est eban', '𝒜𝒜'])(
    'rejects the name %j',
    (name) => {
      expect(validate({ username: name, gameName: name })).toEqual({
        errors: { username: 'invalid_username', gameName: 'invalid_game_name' },
      })
    },
  )

  it.each(['red', 'blue', 'yellow', 'green', 'orange', 'purple'])(
    'accepts the color %s',
    (color) => {
      expect(validate({ color })).toHaveProperty('request')
    },
  )

  it.each(['pink', ''])('rejects the color %j', (color) => {
    expect(validate({ color })).toEqual({ errors: { color: 'invalid_color' } })
  })

  it.each(['none', 'slow', 'normal', 'fast'])(
    'accepts the timer %s',
    (timer) => {
      expect(validate({ timer })).toHaveProperty('request.timer', timer)
    },
  )

  it.each(['blitz', '', 'toString'])('rejects the timer %j', (timer) => {
    expect(validate({ timer })).toEqual({ errors: { timer: 'invalid_timer' } })
  })

  it('labels every timer mode, in the order they are offered', () => {
    expect(Object.entries(TIMER_LABELS)).toEqual([
      ['none', 'No timer'],
      ['slow', 'Slow 60-15'],
      ['normal', 'Normal 30-10'],
      ['fast', 'Fast 10-5'],
    ])
  })

  it.each([2, 3, 4, 5])('accepts %i max players', (maxPlayers) => {
    expect(validate({ maxPlayers })).toHaveProperty('request')
  })

  it.each([1, 6, 2.5, Number.NaN])('rejects %d max players', (maxPlayers) => {
    expect(validate({ maxPlayers })).toEqual({
      errors: { maxPlayers: 'invalid_max_players' },
    })
  })

  it.each([
    [8, 8],
    [30, 8],
    [30, 30],
  ])('accepts a %i x %i board', (boardWidth, boardHeight) => {
    expect(validate({ boardWidth, boardHeight })).toHaveProperty('request')
  })

  it.each([
    [8, 30],
    [7, 7],
    [31, 10],
    [10, 7],
    [12.5, 10],
    [Number.NaN, 10],
  ])('rejects a %d x %d board', (boardWidth, boardHeight) => {
    expect(validate({ boardWidth, boardHeight })).toEqual({
      errors: { board: 'invalid_board' },
    })
  })
})

describe('validateJoinDraft', () => {
  const draft = { gameName: 'Partida 1', username: 'Ana', color: 'blue' }

  it('returns the typed request with a trimmed username', () => {
    expect(validateJoinDraft({ ...draft, username: '  Ana  ' })).toEqual({
      request: draft,
    })
  })

  it('rejects a short username', () => {
    expect(validateJoinDraft({ ...draft, username: 'Al' })).toEqual({
      errors: { username: 'invalid_username' },
    })
  })

  it('rejects a missing color', () => {
    expect(validateJoinDraft({ ...draft, color: '' })).toEqual({
      errors: { color: 'invalid_color' },
    })
  })

  it('reports the errors in the order the server checks them', () => {
    const result = validateJoinDraft({ ...draft, username: 'Al', color: '' })

    expect('errors' in result && Object.keys(result.errors)).toEqual([
      'username',
      'color',
    ])
  })
})

describe('validateAIDraft', () => {
  const draft: AIGameDraft = {
    username: '  Esteban ',
    color: 'red',
    difficulty: 'medium',
    boardWidth: 10,
    boardHeight: 8,
    timer: 'none',
  }
  const validateAI = (overrides: Partial<AIGameDraft>) =>
    validateAIDraft({ ...draft, ...overrides })

  it('returns the typed request with a trimmed username', () => {
    expect(validateAI({})).toEqual({
      request: { ...draft, username: 'Esteban' },
    })
  })

  it('labels every difficulty, in the order they are offered', () => {
    expect(Object.entries(DIFFICULTY_LABELS)).toEqual([
      ['easy', 'Easy'],
      ['medium', 'Medium'],
      ['hard', 'Hard'],
      ['very_hard', 'Very Hard'],
    ])
  })

  it('names the AI player after its difficulty', () => {
    expect(aiName('hard')).toBe('AI (Hard)')
    expect(aiName('very_hard')).toBe('AI (Very Hard)')
  })

  it.each(['easy', 'medium', 'hard', 'very_hard'])('accepts the difficulty %s', (difficulty) => {
    expect(validateAI({ difficulty })).toHaveProperty('request')
  })

  it.each(['', 'expert', 'toString', 'very hard', 'Very_Hard'])('rejects the difficulty %j', (difficulty) => {
    expect(validateAI({ difficulty })).toEqual({
      errors: { difficulty: 'invalid_difficulty' },
    })
  })

  it('rejects the name of the AI player, ignoring case and spaces', () => {
    expect(validateAI({ username: ' ai (easy) ', difficulty: 'easy' })).toEqual({
      errors: { username: 'username_taken' },
    })
  })

  it('rejects the name of the Very Hard AI', () => {
    expect(validateAI({ username: 'ai (very hard)', difficulty: 'very_hard' })).toEqual({
      errors: { username: 'username_taken' },
    })
  })

  it("accepts another level's AI name", () => {
    expect(validateAI({ username: 'AI (Easy)', difficulty: 'hard' })).toHaveProperty(
      'request',
    )
  })

  it('applies the board, color and timer rules of create_game', () => {
    expect(
      validateAI({ color: '', boardWidth: 8, boardHeight: 10, timer: 'blitz' }),
    ).toEqual({
      errors: {
        color: 'invalid_color',
        board: 'invalid_board',
        timer: 'invalid_timer',
      },
    })
  })

  it('reports the errors in the order the server checks them', () => {
    const result = validateAI({
      username: 'Al',
      color: '',
      difficulty: '',
      boardWidth: 7,
      timer: '',
    })

    expect('errors' in result && Object.keys(result.errors)).toEqual([
      'username',
      'color',
      'difficulty',
      'board',
      'timer',
    ])
  })
})
