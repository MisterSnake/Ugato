import { beforeEach, describe, expect, it, vi } from 'vitest'
import { FakeWebSocket } from '../test/FakeWebSocket'
import { createGameSocket } from './gameSocket'
import { makeState } from '../test/gameState'
import type { CreateGameRequest, GameSummary, Preparation } from './types'

const request: CreateGameRequest = {
  username: 'Esteban',
  color: 'red',
  gameName: 'Partida 1',
  maxPlayers: 2,
  boardWidth: 12,
  boardHeight: 10,
  timer: 'none',
}

const game: GameSummary = {
  name: 'Partida 1',
  maxPlayers: 2,
  boardWidth: 12,
  boardHeight: 10,
  timer: 'none',
  status: 'waiting',
  players: [{ name: 'Esteban', color: 'red' }],
}

const SOCKET_URL = 'ws://test/api/ws'

function connect() {
  const client = createGameSocket(SOCKET_URL, FakeWebSocket)
  return { client, server: FakeWebSocket.latest }
}

describe('createGameSocket', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
  })

  it('connects to the given URL', () => {
    expect(connect().server.url).toBe(SOCKET_URL)
  })

  it('sends create_game once the socket opens', () => {
    const { client, server } = connect()

    client.createGame(request)
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([{ type: 'create_game', ...request }])
  })

  it('sends create_game immediately when the socket is already open', () => {
    const { client, server } = connect()
    server.simulateOpen()

    client.createGame(request)

    expect(server.sent).toEqual([{ type: 'create_game', ...request }])
  })

  it('sends subscribe_lobby once the socket opens', () => {
    const { client, server } = connect()

    client.subscribeLobby()
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
  })

  it('sends subscribe_lobby immediately when the socket is already open', () => {
    const { client, server } = connect()
    server.simulateOpen()

    client.subscribeLobby()

    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
  })

  it('passes game_created to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_created', handler)

    server.simulateMessage({ type: 'game_created', game })

    expect(handler).toHaveBeenCalledExactlyOnceWith(game)
  })

  it('passes games_list to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('games_list', handler)

    server.simulateMessage({ type: 'games_list', games: [game] })

    expect(handler).toHaveBeenCalledExactlyOnceWith({
      games: [game],
      aiAvailable: false,
    })
  })

  it('passes whether games against the AI are available', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('games_list', handler)

    server.simulateMessage({ type: 'games_list', games: [], aiAvailable: true })

    expect(handler).toHaveBeenCalledExactlyOnceWith({
      games: [],
      aiAvailable: true,
    })
  })

  it('sends create_ai_game with the request, queued until the socket opens', () => {
    const { client, server } = connect()

    client.createAIGame({
      username: 'Esteban',
      color: 'red',
      difficulty: 'hard',
      boardWidth: 10,
      boardHeight: 8,
      timer: 'normal',
    })
    server.simulateOpen()

    expect(server.sent).toEqual([
      {
        type: 'create_ai_game',
        username: 'Esteban',
        color: 'red',
        difficulty: 'hard',
        boardWidth: 10,
        boardHeight: 8,
        timer: 'normal',
      },
    ])
  })

  it('passes the game of a game_started against the AI', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_started', handler)
    const state = makeState()

    server.simulateMessage({ type: 'game_started', state, game })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ state, game })
  })

  it('passes errors to their handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('error', handler)

    server.simulateMessage({
      type: 'error',
      field: 'gameName',
      code: 'name_taken',
    })

    expect(handler).toHaveBeenCalledExactlyOnceWith({
      field: 'gameName',
      code: 'name_taken',
    })
  })

  it('sends cancel_game and keeps the socket open', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('close', handler)
    server.simulateOpen()

    client.cancel()

    expect(server.sent).toEqual([{ type: 'cancel_game' }])
    expect(server.closed).toBe(false)
    expect(handler).not.toHaveBeenCalled()
  })

  it('reports close() as intentional', () => {
    const { client } = connect()
    const handler = vi.fn()
    client.on('close', handler)

    client.close()

    expect(handler).toHaveBeenCalledExactlyOnceWith({ intentional: true })
  })

  it('reports a server-side close as unintentional', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('close', handler)
    server.simulateOpen()

    server.simulateServerClose()

    expect(handler).toHaveBeenCalledExactlyOnceWith({ intentional: false })
  })
})

describe('createGameSocket joining and leaving', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
  })

  const joinRequest = {
    gameName: 'Partida 1',
    username: 'Ana',
    color: 'blue',
  } as const

  it('sends join_game once the socket opens', () => {
    const { client, server } = connect()

    client.joinGame(joinRequest)
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([{ type: 'join_game', ...joinRequest }])
  })

  it('sends leave_game and keeps the socket open', () => {
    const { client, server } = connect()
    server.simulateOpen()

    client.leave()

    expect(server.sent).toEqual([{ type: 'leave_game' }])
    expect(server.closed).toBe(false)
  })

  it.each(['game_joined', 'game_updated'] as const)(
    'passes %s to its handlers',
    (event) => {
      const { client, server } = connect()
      const handler = vi.fn()
      client.on(event, handler)

      server.simulateMessage({ type: event, game })

      expect(handler).toHaveBeenCalledExactlyOnceWith(game)
    },
  )

  it('passes game_closed to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_closed', handler)

    server.simulateMessage({ type: 'game_closed' })

    expect(handler).toHaveBeenCalledOnce()
  })

  it('passes a join error to the error handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('error', handler)

    server.simulateMessage({
      type: 'error',
      field: 'gameName',
      code: 'game_full',
    })

    expect(handler).toHaveBeenCalledExactlyOnceWith({
      field: 'gameName',
      code: 'game_full',
    })
  })
})

describe('createGameSocket playing', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
  })

  it('sends mark_cell and choose_u, queued until the socket opens', () => {
    const { client, server } = connect()

    client.markCell(2, 3)
    client.chooseU(1)
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([
      { type: 'mark_cell', row: 2, col: 3 },
      { type: 'choose_u', index: 1 },
    ])
  })

  it('passes the state of game_started to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_started', handler)
    const state = { currentPlayer: 'Ana' }

    server.simulateMessage({ type: 'game_started', state })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ state, game: undefined })
  })

  it('passes the state of game_state to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_state', handler)
    const state = { currentPlayer: 'Ana' }

    server.simulateMessage({ type: 'game_state', state })

    expect(handler).toHaveBeenCalledExactlyOnceWith(state)
  })

  it('passes game_over to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_over', handler)
    const over = {
      winners: ['Ana'],
      scores: { Ana: 1 },
      reason: 'board_full',
      board: [[null]],
    }

    server.simulateMessage({ type: 'game_over', ...over })

    expect(handler).toHaveBeenCalledExactlyOnceWith(over)
  })
})

describe('createGameSocket voting', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
  })

  it('sends propose_end and vote_end, queued until the socket opens', () => {
    const { client, server } = connect()

    client.proposeEnd()
    client.voteEnd(true)
    client.voteEnd(false)
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([
      { type: 'propose_end' },
      { type: 'vote_end', end: true },
      { type: 'vote_end', end: false },
    ])
  })

  it('passes turn_timed_out to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('turn_timed_out', handler)

    server.simulateMessage({ type: 'turn_timed_out', player: 'Ana' })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ player: 'Ana' })
  })

  it('passes vote_failed to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('vote_failed', handler)
    const failed = { proposer: 'Ana', endVotes: 1, continueVotes: 2 }

    server.simulateMessage({ type: 'vote_failed', ...failed })

    expect(handler).toHaveBeenCalledExactlyOnceWith(failed)
  })

  it('passes inactivity_alert to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('inactivity_alert', handler)

    server.simulateMessage({ type: 'inactivity_alert', seconds: 20 })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ seconds: 20 })
  })

  it.each(['inactivity_cleared', 'removed_for_inactivity'] as const)(
    'passes %s to its handlers',
    (event) => {
      const { client, server } = connect()
      const handler = vi.fn()
      client.on(event, handler)

      server.simulateMessage({ type: event })

      expect(handler).toHaveBeenCalledOnce()
    },
  )

  it('passes player_removed to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('player_removed', handler)

    server.simulateMessage({ type: 'player_removed', player: 'Ana' })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ player: 'Ana' })
  })

  it('passes a state with its preparation to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('game_started', handler)
    const preparation: Preparation = {
      secondsLeft: 30,
      ready: 0,
      total: 2,
      youReady: false,
    }
    const state = makeState({ preparation })

    server.simulateMessage({ type: 'game_started', state })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ state, game: undefined })
  })

  it('sends player_ready, queued until the socket opens', () => {
    const { client, server } = connect()

    client.ready()
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([{ type: 'player_ready' }])
  })

  it('sends still_here, queued until the socket opens', () => {
    const { client, server } = connect()

    client.stillHere()
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([{ type: 'still_here' }])
  })
})

describe('createGameSocket waiting timeout', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
  })

  it('passes wait_alert to its handlers', () => {
    const { client, server } = connect()
    const handler = vi.fn()
    client.on('wait_alert', handler)

    server.simulateMessage({ type: 'wait_alert', seconds: 60 })

    expect(handler).toHaveBeenCalledExactlyOnceWith({ seconds: 60 })
  })

  it.each(['wait_cleared', 'wait_expired'] as const)(
    'passes %s to its handlers',
    (event) => {
      const { client, server } = connect()
      const handler = vi.fn()
      client.on(event, handler)

      server.simulateMessage({ type: event })

      expect(handler).toHaveBeenCalledOnce()
    },
  )

  it('sends keep_waiting and start_game, queued until the socket opens', () => {
    const { client, server } = connect()

    client.keepWaiting()
    client.startGame()
    expect(server.sent).toEqual([])
    server.simulateOpen()

    expect(server.sent).toEqual([
      { type: 'keep_waiting' },
      { type: 'start_game' },
    ])
  })
})
