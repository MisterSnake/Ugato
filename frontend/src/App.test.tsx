import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { createGameSocket } from './game/gameSocket'
import type { GameSocketFactory } from './game/gameSocket'
import type { GameSummary } from './game/types'
import { FakeWebSocket } from './test/FakeWebSocket'
import { makeState } from './test/gameState'

const game: GameSummary = {
  name: 'Partida 1',
  maxPlayers: 2,
  boardWidth: 12,
  boardHeight: 10,
  timer: 'none',
  status: 'waiting',
  players: [{ name: 'Esteban', color: 'red' }],
}

const fakeSocketFactory: GameSocketFactory = (url) =>
  createGameSocket(url, FakeWebSocket)

function renderApp() {
  const view = render(
    <StrictMode>
      <App createSocket={fakeSocketFactory} />
    </StrictMode>,
  )
  return { ...view, user: userEvent.setup() }
}

function receiveGames(server: FakeWebSocket, games: GameSummary[] = []) {
  receive(server, { type: 'games_list', games })
}

// StrictMode opens, closes and reopens; the latest socket is the live one.
function renderLobby() {
  const app = renderApp()
  const server = FakeWebSocket.latest
  act(() => server.simulateOpen())
  receiveGames(server)
  return { ...app, server }
}

async function fillAndSubmitForm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Create game' }))
  await user.type(screen.getByLabelText('Your name'), 'Esteban')
  await user.click(screen.getByRole('radio', { name: 'Red' }))
  await user.type(screen.getByLabelText('Game name'), 'Partida 1')
  await user.clear(screen.getByLabelText('Board width'))
  await user.type(screen.getByLabelText('Board width'), '12')
  await user.clear(screen.getByLabelText('Board height'))
  await user.type(screen.getByLabelText('Board height'), '10')
  await user.click(screen.getByRole('button', { name: 'Create' }))
}

async function submitForm() {
  const app = renderLobby()
  await fillAndSubmitForm(app.user)
  return app
}

function receive(server: FakeWebSocket, message: object) {
  act(() => server.simulateMessage(message))
}

beforeEach(() => {
  FakeWebSocket.instances = []
  window.sessionStorage.clear()
})

describe('App flow', () => {
  it('creates exactly one socket and subscribes on load', () => {
    render(<App createSocket={fakeSocketFactory} />)

    expect(FakeWebSocket.instances).toHaveLength(1)
    const [server] = FakeWebSocket.instances
    act(() => server.simulateOpen())

    expect(server.url).toBe(`ws://${window.location.host}/api/ws`)
    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
  })

  it('keeps only one socket open under StrictMode', () => {
    renderApp()

    expect(
      FakeWebSocket.instances.filter((socket) => !socket.closed),
    ).toEqual([FakeWebSocket.latest])
  })

  it('shows the games once the first list arrives', () => {
    renderApp()
    const server = FakeWebSocket.latest
    act(() => server.simulateOpen())

    expect(screen.getByText('Loading games...')).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
    receiveGames(server, [game])

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(screen.queryByText('Loading games...')).not.toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
  })

  it('replaces the list with each new one', () => {
    const { server } = renderLobby()
    receiveGames(server, [game])

    receiveGames(server)

    expect(screen.queryByText('Partida 1')).not.toBeInTheDocument()
    expect(screen.getByText('No games yet. Create one!')).toBeInTheDocument()
  })

  it('sends the form data over the socket', async () => {
    const { server } = await submitForm()

    expect(server.sent.slice(1)).toEqual([
      {
        type: 'create_game',
        username: 'Esteban',
        color: 'red',
        gameName: 'Partida 1',
        maxPlayers: 2,
        boardWidth: 12,
        boardHeight: 10,
        timer: 'none',
      },
    ])
  })

  it('creates the game without opening a new socket', async () => {
    const createSocket = vi.fn(fakeSocketFactory)
    const user = userEvent.setup()
    render(<App createSocket={createSocket} />)
    const server = FakeWebSocket.latest
    act(() => server.simulateOpen())
    receiveGames(server)

    await fillAndSubmitForm(user)

    expect(createSocket).toHaveBeenCalledOnce()
    expect(server.sent).toMatchObject([
      { type: 'subscribe_lobby' },
      { type: 'create_game' },
    ])
  })

  it('locks the user in the waiting screen once the game is created', async () => {
    const { server } = await submitForm()

    receive(server, { type: 'game_created', game })

    expect(screen.getByText('Waiting for players...')).toBeInTheDocument()
    expect(
      screen.getAllByRole('button').map((button) => button.textContent),
    ).toEqual(['Cancel game'])
  })

  it('reuses the open socket when the form is submitted again', async () => {
    const { server, user } = await submitForm()
    receive(server, { type: 'error', field: 'gameName', code: 'name_taken' })

    await user.type(screen.getByLabelText('Game name'), '2')
    await user.click(screen.getByRole('button', { name: 'Create' }))

    expect(server.sent).toMatchObject([
      { type: 'subscribe_lobby' },
      { type: 'create_game', gameName: 'Partida 1' },
      { type: 'create_game', gameName: 'Partida 12' },
    ])
  })

  it('closes the socket when it unmounts', async () => {
    const { server, unmount } = await submitForm()

    unmount()

    expect(server.closed).toBe(true)
  })
})

async function reachWaitingScreen() {
  const app = await submitForm()
  receive(app.server, { type: 'game_created', game })
  return app
}

const createGameButton = () =>
  screen.getByRole('button', { name: 'Create game' })

function expectDisconnectedLobby() {
  expect(screen.getByText("Can't reach the server.")).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  expect(createGameButton()).toBeDisabled()
}

describe('App WebSocket endpoint', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('connects to the URL set in VITE_WS_URL', () => {
    vi.stubEnv('VITE_WS_URL', 'wss://backend.example/api/ws')

    render(<App createSocket={fakeSocketFactory} />)

    expect(FakeWebSocket.latest.url).toBe('wss://backend.example/api/ws')
  })

  it('connects to the page origin without VITE_WS_URL', () => {
    vi.stubEnv('VITE_WS_URL', undefined)

    render(<App createSocket={fakeSocketFactory} />)

    expect(FakeWebSocket.latest.url).toBe(
      `ws://${window.location.host}/api/ws`,
    )
  })
})

describe('App cancel and lost connection', () => {
  it('returns to a current lobby over the same connection on cancel', async () => {
    const { server, user } = await reachWaitingScreen()
    const socketCount = FakeWebSocket.instances.length
    receiveGames(server, [{ ...game, name: 'Duel' }])

    await user.click(screen.getByRole('button', { name: 'Cancel game' }))

    expect(screen.getByText('Duel')).toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
    expect(server.closed).toBe(false)
    expect(FakeWebSocket.instances).toHaveLength(socketCount)
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('creates the next game on the same connection after cancelling', async () => {
    const { server, user } = await reachWaitingScreen()
    await user.click(screen.getByRole('button', { name: 'Cancel game' }))

    await fillAndSubmitForm(user)

    expect(FakeWebSocket.latest).toBe(server)
    expect(server.sent.map((message) => (message as { type: string }).type))
      .toEqual(['subscribe_lobby', 'create_game', 'cancel_game', 'create_game'])
  })

  it('cancels the game and returns home with no notice', async () => {
    const { server, user } = await reachWaitingScreen()

    await user.click(screen.getByRole('button', { name: 'Cancel game' }))

    expect(server.sent.at(-1)).toEqual({ type: 'cancel_game' })
    expect(createGameButton()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the disconnected lobby when the connection is lost on it', () => {
    const { server } = renderLobby()
    receiveGames(server, [game])

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.queryByText('Partida 1')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the disconnected lobby if the server cannot be reached', () => {
    renderApp()

    act(() => FakeWebSocket.latest.simulateServerClose())

    expectDisconnectedLobby()
  })

  it('leaves the form for the disconnected lobby, with no notice', async () => {
    const { server, user } = renderLobby()
    await user.click(createGameButton())

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('leaves the waiting screen with a notice', async () => {
    const { server } = await reachWaitingScreen()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Connection lost, the game was removed',
    )
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('does not reconnect on its own', () => {
    vi.useFakeTimers()
    try {
      const { server } = renderLobby()
      const socketCount = FakeWebSocket.instances.length
      act(() => server.simulateServerClose())

      act(() => vi.advanceTimersByTime(10 * 60 * 1000))

      expect(FakeWebSocket.instances).toHaveLength(socketCount)
      expectDisconnectedLobby()
    } finally {
      vi.useRealTimers()
    }
  })

  it('connects and subscribes again on Retry', async () => {
    const { server, user } = renderLobby()
    const socketCount = FakeWebSocket.instances.length
    act(() => server.simulateServerClose())

    await user.click(screen.getByRole('button', { name: 'Retry' }))

    expect(FakeWebSocket.instances).toHaveLength(socketCount + 1)
    const retried = FakeWebSocket.latest
    act(() => retried.simulateOpen())
    expect(retried.sent).toEqual([{ type: 'subscribe_lobby' }])
    expect(screen.getByText('Loading games...')).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()

    receiveGames(retried, [game])

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
  })

  it('creates a game on the retried connection', async () => {
    const { server, user } = await reachWaitingScreen()
    act(() => server.simulateServerClose())
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    const retried = FakeWebSocket.latest
    act(() => retried.simulateOpen())
    receiveGames(retried)

    await fillAndSubmitForm(user)

    expect(retried.sent).toMatchObject([
      { type: 'subscribe_lobby' },
      { type: 'create_game' },
    ])
  })

  it('keeps the form open and shows a name_taken error', async () => {
    const { server } = await submitForm()

    receive(server, { type: 'error', field: 'gameName', code: 'name_taken' })

    expect(screen.getByLabelText('Game name')).toHaveValue('Partida 1')
    expect(screen.getByLabelText('Game name')).toHaveAccessibleDescription(
      'That game name is already taken.',
    )
  })
})

const cancelButton = () => screen.getByRole('button', { name: 'Cancel' })
const createButton = () => screen.getByRole('button', { name: 'Create' })

describe('App create-game form cancel', () => {
  it('returns to the current lobby without sending anything', async () => {
    const { server, user } = renderLobby()
    receiveGames(server, [game])
    await user.click(createGameButton())

    await user.click(cancelButton())

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
    expect(FakeWebSocket.latest).toBe(server)
  })

  it('returns to the lobby after a server error, sending nothing more', async () => {
    const { server, user } = await submitForm()
    receive(server, { type: 'error', field: 'gameName', code: 'name_taken' })
    const sentBefore = server.sent.length

    await user.click(cancelButton())

    expect(createGameButton()).toBeEnabled()
    expect(server.sent).toHaveLength(sentBefore)
  })

  it('opens an empty form with defaults after cancelling', async () => {
    const { user } = renderLobby()
    await user.click(createGameButton())
    await user.type(screen.getByLabelText('Your name'), 'Esteban')
    await user.type(screen.getByLabelText('Game name'), 'Partida 1')

    await user.click(cancelButton())
    await user.click(createGameButton())

    expect(screen.getByLabelText('Your name')).toHaveValue('')
    expect(screen.getByLabelText('Game name')).toHaveValue('')
    expect(
      within(screen.getByRole('group', { name: 'Max players' })).getByRole(
        'radio',
        { name: '2' },
      ),
    ).toBeChecked()
    expect(screen.getByLabelText('Board width')).toHaveValue(8)
    expect(screen.getByLabelText('Board height')).toHaveValue(8)
    expect(screen.getByLabelText('Timer')).toHaveDisplayValue('No timer')
  })
})

const createGameRequests = (server: FakeWebSocket) =>
  server.sent.filter(
    (message) => (message as { type: string }).type === 'create_game',
  )

describe('App create-game form while submitting', () => {
  it('sends one create_game and disables Create and Cancel', async () => {
    const { server, user } = await submitForm()

    expect(createGameRequests(server)).toHaveLength(1)
    expect(createButton()).toBeDisabled()
    expect(cancelButton()).toBeDisabled()

    await user.click(createButton())

    expect(createGameRequests(server)).toHaveLength(1)
  })

  it('does not lock the buttons when the form is invalid', async () => {
    const { server, user } = renderLobby()
    await user.click(createGameButton())

    await user.click(createButton())

    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
    expect(createButton()).toBeEnabled()
    expect(cancelButton()).toBeEnabled()
  })

  it('unlocks the buttons when the server replies with an error', async () => {
    const { server } = await submitForm()

    receive(server, { type: 'error', field: 'gameName', code: 'name_taken' })

    expect(screen.getByLabelText('Game name')).toHaveAccessibleDescription(
      'That game name is already taken.',
    )
    expect(createButton()).toBeEnabled()
    expect(cancelButton()).toBeEnabled()
  })

  it('shows the waiting screen when the game is created', async () => {
    const { server } = await submitForm()

    receive(server, { type: 'game_created', game })

    expect(screen.getByText('Waiting for players...')).toBeInTheDocument()
  })

  it('shows the disconnected lobby when the connection is lost', async () => {
    const { server } = await submitForm()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
  })
})

// A refresh discards the whole app; only browser storage survives it.
function refresh(app: { unmount: () => void }) {
  app.unmount()
  return renderApp()
}

describe('App after a page refresh', () => {
  it('shows the notice if a game was waiting', async () => {
    refresh(await reachWaitingScreen())

    expect(createGameButton()).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Connection lost, the game was removed',
    )
  })

  it('shows the notice only once', async () => {
    refresh(refresh(await reachWaitingScreen()))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows no notice if no game was created', async () => {
    refresh(await submitForm())

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows no notice after the game was cancelled', async () => {
    const app = await reachWaitingScreen()
    await app.user.click(screen.getByRole('button', { name: 'Cancel game' }))

    refresh(app)

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows no notice after a lost connection was already reported', async () => {
    const app = await reachWaitingScreen()
    act(() => app.server.simulateServerClose())

    refresh(app)

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

const duel: GameSummary = {
  name: 'Duel',
  maxPlayers: 3,
  boardWidth: 12,
  boardHeight: 10,
  timer: 'none',
  status: 'waiting',
  players: [{ name: 'Esteban', color: 'red' }],
}

function withPlayers(
  base: GameSummary,
  ...players: GameSummary['players']
): GameSummary {
  return { ...base, players: [...base.players, ...players] }
}

const ana = { name: 'Ana', color: 'blue' } as const
const luis = { name: 'Luis', color: 'green' } as const
const duelWithAna = withPlayers(duel, ana)
const fullDuel = withPlayers(duelWithAna, luis)
const startedDuel: GameSummary = { ...fullDuel, status: 'playing' }

const button = (name: string) => screen.getByRole('button', { name })

async function openJoinForm() {
  const app = renderLobby()
  receiveGames(app.server, [duel])
  await app.user.click(button('Join'))
  return app
}

async function submitJoinForm() {
  const app = await openJoinForm()
  await app.user.type(screen.getByLabelText('Your name'), 'Ana')
  await app.user.click(screen.getByRole('radio', { name: 'Blue' }))
  await app.user.click(button('Join'))
  return app
}

const joinFormTitle = () =>
  screen.queryByRole('heading', { name: 'Join Duel' })

describe('App joining a game', () => {
  it('opens the join form without sending anything', async () => {
    const { server } = await openJoinForm()

    expect(joinFormTitle()).toBeInTheDocument()
    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
  })

  it('sends join_game over the same socket', async () => {
    const socketCount = () => FakeWebSocket.instances.length
    const { server } = await submitJoinForm()

    expect(server.sent.slice(1)).toEqual([
      { type: 'join_game', gameName: 'Duel', username: 'Ana', color: 'blue' },
    ])
    expect(FakeWebSocket.latest).toBe(server)
    expect(socketCount()).toBeLessThanOrEqual(2)
  })

  it('shows the player waiting room once joined', async () => {
    const { server } = await submitJoinForm()

    receive(server, { type: 'game_joined', game: duelWithAna })
    receiveGames(server, [duelWithAna])

    expect(screen.getByText('Waiting for players...')).toBeInTheDocument()
    expect(
      screen.getAllByRole('button').map((element) => element.textContent),
    ).toEqual(['Leave game'])
    expect(window.sessionStorage.getItem('ugato.waitingGame')).toBe('player')
  })

  it('goes back to the lobby without sending anything', async () => {
    const { server, user } = await openJoinForm()

    await user.click(button('Back'))

    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(server.sent).toEqual([{ type: 'subscribe_lobby' }])
  })
})

const FULL_NOTICE = 'That game is full'
const GONE_NOTICE = 'That game is no longer available'
const STARTED_NOTICE = 'That game has already started'

function expectLobbyWithNotice(notice: string) {
  expect(createGameButton()).toBeInTheDocument()
  expect(screen.getByRole('alert').textContent).toBe(notice)
}

describe('App join form', () => {
  it.each([
    ['starts', [startedDuel], STARTED_NOTICE],
    ['disappears', [], GONE_NOTICE],
  ])('returns to the lobby when the game %s', async (_, games, notice) => {
    const { server } = await openJoinForm()

    receiveGames(server, games)

    expectLobbyWithNotice(notice)
  })

  it('disables a color as soon as the lobby reports it taken', async () => {
    const { server, user } = await openJoinForm()
    await user.click(screen.getByRole('radio', { name: 'Blue' }))

    receiveGames(server, [duelWithAna])

    expect(joinFormTitle()).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Blue' })).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'Blue' })).not.toBeChecked()
  })

  it.each([
    ['game_full', FULL_NOTICE],
    ['game_not_found', GONE_NOTICE],
    ['game_in_progress', STARTED_NOTICE],
  ])('returns to the lobby on a %s error', async (code, notice) => {
    const { server } = await submitJoinForm()

    receive(server, { type: 'error', field: 'gameName', code })

    expectLobbyWithNotice(notice)
  })

  it('stays on the form to show a taken username', async () => {
    const { server } = await submitJoinForm()

    receive(server, {
      type: 'error',
      field: 'username',
      code: 'username_taken',
    })

    expect(joinFormTitle()).toBeInTheDocument()
    expect(screen.getByLabelText('Your name')).toHaveValue('Ana')
    expect(screen.getByLabelText('Your name')).toHaveAccessibleDescription(
      'That name is already used in this game.',
    )
  })

  it('ignores a late join error once the user is back on the lobby', async () => {
    const { server, user } = await submitJoinForm()
    await user.click(button('Back'))

    receive(server, { type: 'error', field: 'color', code: 'color_taken' })

    expect(createGameButton()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('leaves for the disconnected lobby, with no notice', async () => {
    const { server } = await openJoinForm()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

async function joinDuel() {
  const app = await submitJoinForm()
  receive(app.server, { type: 'game_joined', game: duelWithAna })
  receiveGames(app.server, [duelWithAna])
  return app
}

describe('App waiting room', () => {
  it.each([
    ['host', reachWaitingScreen, withPlayers(game, ana)],
    ['player', joinDuel, fullDuel],
  ])('updates the player list for a %s', async (_, reach, updated) => {
    const { server } = await reach()
    const before = screen.getAllByRole('listitem').length

    receive(server, { type: 'game_updated', game: updated })

    expect(screen.getAllByRole('listitem')).toHaveLength(before + 1)
    expect(
      screen.getByText(`${updated.players.length} / ${updated.maxPlayers}`),
    ).toBeInTheDocument()
  })

  it('ignores a roster update when the user is not waiting', () => {
    const { server } = renderLobby()

    receive(server, { type: 'game_updated', game: duelWithAna })

    expect(createGameButton()).toBeInTheDocument()
  })

  it('leaves the game over the same connection, with no notice', async () => {
    const { server, user } = await joinDuel()
    const socketCount = FakeWebSocket.instances.length

    await user.click(button('Leave game'))

    expect(server.sent.at(-1)).toEqual({ type: 'leave_game' })
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(server.closed).toBe(false)
    expect(FakeWebSocket.instances).toHaveLength(socketCount)
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('returns to the lobby when the host closes the game', async () => {
    const { server } = await joinDuel()

    receive(server, { type: 'game_closed' })

    expectLobbyWithNotice('The host closed the game')
    expect(createGameButton()).toBeEnabled()
    expect(window.sessionStorage).toHaveLength(0)
  })
})

describe('App lost connection as a player', () => {
  const PLAYER_NOTICE = 'Connection lost, you left the game'

  it('shows that the player left the game', async () => {
    const { server } = await joinDuel()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.getByRole('alert').textContent).toBe(PLAYER_NOTICE)
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('shows the notice once after a page refresh', async () => {
    const refreshed = refresh(await joinDuel())

    expect(screen.getByRole('alert').textContent).toBe(PLAYER_NOTICE)
    refresh(refreshed)

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

const startedGame: GameSummary = {
  ...withPlayers(game, ana),
  status: 'playing',
}

// The host is "Esteban", and "Ana" moves first.
const opening = makeState()

async function startAsHost() {
  const app = await reachWaitingScreen()
  receive(app.server, { type: 'game_updated', game: startedGame })
  receive(app.server, { type: 'game_started', state: opening })
  receiveGames(app.server, [startedGame])
  return app
}

/** Join the last seat of "Duel" as "Ana", which starts it. */
async function startAsPlayer(state = opening) {
  const app = await submitJoinForm()
  const started: GameSummary = { ...duelWithAna, status: 'playing' }
  // Both arrive before React has rendered the waiting room.
  act(() => {
    app.server.simulateMessage({ type: 'game_joined', game: started })
    app.server.simulateMessage({ type: 'game_started', state })
  })
  receiveGames(app.server, [started])
  return app
}

const turnBar = () => screen.getByTestId('turn-bar')

const scoreRows = () =>
  within(screen.getByRole('list', { name: 'Players' }))
    .getAllByRole('listitem')
    .map((row) => row.textContent)

function clickCell(row: number, col: number) {
  const cell = document.querySelector(
    `[data-row="${row}"][data-col="${col}"]`,
  )!
  const mouse = { pointerId: 1, pointerType: 'mouse', button: 0 }
  fireEvent.pointerDown(cell, mouse)
  fireEvent.pointerUp(cell, mouse)
}

describe('App game start', () => {
  it('takes the host from the waiting screen to the game', async () => {
    await startAsHost()

    expect(turnBar()).toHaveTextContent("Ana's turn")
    expect(turnBar()).toHaveTextContent('Ana (Blue)')
    expect(scoreRows()).toEqual(['Ana score 0', 'Esteban score 0'])
    expect(
      screen.queryByRole('button', { name: 'Cancel game' }),
    ).not.toBeInTheDocument()
  })

  it('takes the player who fills the game straight to it', async () => {
    await startAsPlayer()

    expect(turnBar()).toHaveTextContent('Your turn!')
    expect(button('Leave game')).toBeInTheDocument()
    expect(
      screen.queryByText('Waiting for players...'),
    ).not.toBeInTheDocument()
  })

  it('knows who a player is when others joined first', async () => {
    const app = await joinDuel()
    const started: GameSummary = startedDuel

    receive(app.server, { type: 'game_updated', game: started })
    receive(app.server, {
      type: 'game_started',
      state: makeState({
        turnOrder: ['Ana', 'Esteban', 'Luis'],
        scores: { Ana: 0, Esteban: 0, Luis: 0 },
      }),
    })

    expect(turnBar()).toHaveTextContent('Your turn!')
  })

  it('ignores a start that arrives after the user left', async () => {
    const { server, user } = await joinDuel()
    await user.click(button('Leave game'))

    receive(server, { type: 'game_started', state: opening })

    expect(
      server.sent.filter(
        (message) => (message as { type: string }).type === 'leave_game',
      ),
    ).toHaveLength(1)
    expect(createGameButton()).toBeInTheDocument()
    expect(window.sessionStorage).toHaveLength(0)
  })
})

describe('App preparation', () => {
  const preparing = makeState({
    preparation: { secondsLeft: 30, ready: 0, total: 2, youReady: false },
  })

  it('shows the preparation and sends player_ready once', async () => {
    const { server, user } = await startAsPlayer(preparing)

    expect(
      screen.getByRole('region', { name: 'Preparation' }),
    ).toHaveTextContent('You play first')
    await user.click(button('I am ready'))

    expect(
      server.sent.filter(
        (message) => (message as { type: string }).type === 'player_ready',
      ),
    ).toEqual([{ type: 'player_ready' }])
  })
})

describe('App moves', () => {
  it('shows each new state', async () => {
    const { server } = await startAsHost()

    receive(server, {
      type: 'game_state',
      state: makeState({
        currentPlayer: 'Esteban',
        scores: { Ana: 1, Esteban: 0 },
      }),
    })

    expect(turnBar()).toHaveTextContent('Your turn!')
    expect(scoreRows()).toEqual(['Ana score 1', 'Esteban score 0'])
  })

  it('sends the cell the user marks', async () => {
    const { server } = await startAsPlayer()

    clickCell(2, 3)

    expect(server.sent.at(-1)).toEqual({ type: 'mark_cell', row: 2, col: 3 })
  })

  it('sends the U the user confirms', async () => {
    const candidates = [0, 1].map((row) =>
      [0, 1, 2, 3, 4].map((col) => ({ row, col })),
    )
    const { server, user } = await startAsPlayer()
    receive(server, {
      type: 'game_state',
      state: makeState({ phase: 'choose', candidates }),
    })

    await user.click(button('Next'))
    await user.click(button('Confirm'))

    expect(server.sent.at(-1)).toEqual({ type: 'choose_u', index: 1 })
  })
})

const voting = makeState({
  vote: {
    proposer: 'Ana',
    voted: 1,
    total: 2,
    secondsLeft: 30,
    yourVote: null,
  },
})
const voteFailed = {
  type: 'vote_failed',
  proposer: 'Ana',
  endVotes: 1,
  continueVotes: 2,
}
const GOES_ON = 'The game goes on (1 to end, 2 to keep playing)'

async function failVote() {
  const app = await startAsHost()
  receive(app.server, { type: 'game_state', state: voting })
  receive(app.server, voteFailed)
  receive(app.server, { type: 'game_state', state: opening })
  return app
}

describe('App voting to end', () => {
  it('sends the proposal and the vote of the user', async () => {
    const { server, user } = await startAsPlayer()

    await user.click(button('Propose ending (2 left)'))
    expect(server.sent.at(-1)).toEqual({ type: 'propose_end' })
    receive(server, {
      type: 'game_state',
      state: { ...voting, vote: { ...voting.vote!, proposer: 'Esteban' } },
    })
    await user.click(button('Keep playing'))

    expect(server.sent.at(-1)).toEqual({ type: 'vote_end', end: false })
  })

  it('keeps the notice through the state sent with the failed vote', async () => {
    await failVote()

    expect(screen.getByText(GOES_ON)).toBeInTheDocument()
  })

  it('keeps the notice until something happens', async () => {
    const { server } = await failVote()

    receive(server, {
      type: 'game_state',
      state: { ...opening, leftPlayers: ['Luis'] },
    })

    expect(screen.getByText(GOES_ON)).toBeInTheDocument()
  })

  it.each([
    ['a new move', { ...opening, lastMove: { row: 2, col: 3 } }],
    ['a new turn', { ...opening, currentPlayer: 'Esteban' }],
    ['a new vote', voting],
  ])('drops the notice after %s', async (_, state) => {
    const { server } = await failVote()

    receive(server, { type: 'game_state', state })

    expect(screen.queryByText(GOES_ON)).not.toBeInTheDocument()
  })

  it('keeps the notice when the last move is only sent again', async () => {
    const moved = { ...opening, lastMove: { row: 2, col: 3 } }
    const { server } = await startAsHost()
    receive(server, { type: 'game_state', state: { ...voting, ...moved } })
    receive(server, voteFailed)

    // Each message is parsed anew, so the move is an equal but new object.
    receive(server, { type: 'game_state', state: moved })

    expect(screen.getByText(GOES_ON)).toBeInTheDocument()
  })
})

// "Ana" moves first, and the user of `startAsHost` is "Esteban".
const passed = { ...opening, currentPlayer: 'Esteban' }
const ANA_TIMED_OUT = 'Ana ran out of time'

async function timeOutAna() {
  const app = await startAsHost()
  receive(app.server, { type: 'turn_timed_out', player: 'Ana' })
  receive(app.server, { type: 'game_state', state: passed })
  return app
}

describe('App turn lost to the clock', () => {
  it('keeps the notice through the state sent with the timeout', async () => {
    await timeOutAna()

    expect(screen.getByText(ANA_TIMED_OUT)).toBeInTheDocument()
  })

  it.each([
    ['a player leaving', { ...passed, leftPlayers: ['Luis'] }],
    [
      'a proposal to end',
      { ...passed, vote: { ...voting.vote!, proposer: 'Esteban' } },
    ],
  ])('keeps the notice after %s', async (_, state) => {
    const { server } = await timeOutAna()

    receive(server, { type: 'game_state', state })

    expect(screen.getByText(ANA_TIMED_OUT)).toBeInTheDocument()
  })

  it('drops the notice after the next move', async () => {
    const { server } = await timeOutAna()

    receive(server, {
      type: 'game_state',
      state: { ...opening, lastMove: { row: 2, col: 3 } },
    })

    expect(screen.queryByText(ANA_TIMED_OUT)).not.toBeInTheDocument()
  })

  it('shows only the latest player to run out of time', async () => {
    const { server } = await timeOutAna()

    receive(server, { type: 'turn_timed_out', player: 'Esteban' })
    receive(server, { type: 'game_state', state: opening })

    expect(screen.getByText('You ran out of time')).toBeInTheDocument()
    expect(screen.queryByText(ANA_TIMED_OUT)).not.toBeInTheDocument()
  })
})

const gameOver = {
  type: 'game_over',
  winners: ['Ana'],
  scores: { Ana: 3, Esteban: 1 },
  reason: 'board_full',
  board: opening.board,
}

describe('App end of the game', () => {
  it('shows the winner screen', async () => {
    const { server } = await startAsHost()

    receive(server, gameOver)

    expect(
      screen.getByRole('heading', { name: 'Ana wins!' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Ana 3')).toBeInTheDocument()
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('returns to the current lobby on Close, sending nothing', async () => {
    const { server, user } = await startAsHost()
    receive(server, gameOver)
    receiveGames(server, [duel])
    const sent = server.sent.length

    await user.click(button('Close'))

    expect(screen.getByText('Duel')).toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(server.sent).toHaveLength(sent)
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('keeps the winner screen if the connection is then lost', async () => {
    const { server, user } = await startAsHost()
    receive(server, gameOver)

    act(() => server.simulateServerClose())
    expect(
      screen.getByRole('heading', { name: 'Ana wins!' }),
    ).toBeInTheDocument()
    await user.click(button('Close'))

    expectDisconnectedLobby()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('App leaving a game in progress', () => {
  const PLAYING_NOTICE = 'Connection lost, you left the game'

  it.each([
    ['host', startAsHost],
    ['player', startAsPlayer],
  ])('sends leave_game for the %s and shows the lobby', async (_, start) => {
    const { server, user } = await start()

    await user.click(button('Leave game'))

    expect(server.sent.at(-1)).toEqual({ type: 'leave_game' })
    expect(server.sent).not.toContainEqual({ type: 'cancel_game' })
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('tells a host who loses the connection that they left', async () => {
    const { server } = await startAsHost()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.getByRole('alert').textContent).toBe(PLAYING_NOTICE)
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('shows the notice once after a refresh', async () => {
    const refreshed = refresh(await startAsHost())

    expect(screen.getByRole('alert').textContent).toBe(PLAYING_NOTICE)
    refresh(refreshed)

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

// The server may start the game before it reads the host's cancel_game, which it
// then ignores. The host would stay seated in a game they cannot see.
describe('App cancelling as the game starts', () => {
  const sentOfType = (server: FakeWebSocket, type: string) =>
    server.sent.filter((message) => (message as { type: string }).type === type)

  async function cancelAsHost() {
    const app = await reachWaitingScreen()
    await app.user.click(button('Cancel game'))
    return app
  }

  it('leaves the game that started anyway', async () => {
    const { server } = await cancelAsHost()

    receive(server, { type: 'game_started', state: opening })

    expect(server.sent.slice(-2)).toEqual([
      { type: 'cancel_game' },
      { type: 'leave_game' },
    ])
    expect(createGameButton()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('leaves it only once', async () => {
    const { server } = await cancelAsHost()

    receive(server, { type: 'game_started', state: opening })
    receive(server, { type: 'game_started', state: opening })

    expect(sentOfType(server, 'leave_game')).toHaveLength(1)
  })

  it('does not leave the next game the user is in', async () => {
    const { server, user } = await cancelAsHost()
    receiveGames(server, [duel])
    await user.click(button('Join'))
    await user.type(screen.getByLabelText('Your name'), 'Ana')
    await user.click(screen.getByRole('radio', { name: 'Blue' }))
    await user.click(button('Join'))

    receive(server, { type: 'game_joined', game: duelWithAna })
    receive(server, { type: 'game_started', state: opening })

    expect(sentOfType(server, 'leave_game')).toEqual([])
    expect(turnBar()).toBeInTheDocument()
  })
})

const idleAlert = () => screen.queryByRole('alertdialog')

function advance(ms: number) {
  act(() => vi.advanceTimersByTime(ms))
}

describe('App inactivity alert', () => {
  // Timeouts stay real: Testing Library and userEvent wait on them.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('appears after one minute idle on the lobby', () => {
    renderLobby()

    advance(59_000)
    expect(idleAlert()).not.toBeInTheDocument()

    advance(1_000)
    expect(idleAlert()).toBeInTheDocument()
  })

  it('appears after one minute idle on the create-game form', async () => {
    const { user } = renderLobby()
    await user.click(createGameButton())

    advance(60_000)

    expect(idleAlert()).toBeInTheDocument()
    expect(screen.getByLabelText('Your name')).toBeInTheDocument()
  })

  it('appears after one minute idle on the join form', async () => {
    await openJoinForm()

    advance(60_000)

    expect(idleAlert()).toBeInTheDocument()
    expect(joinFormTitle()).toBeInTheDocument()
  })

  it('makes the screen behind it inert', () => {
    renderLobby()

    advance(60_000)

    expect(createGameButton().closest('[inert]')).not.toBeNull()
  })

  it.each([
    ['in the waiting room', reachWaitingScreen],
    ['during a game', startAsHost],
  ])('never appears %s', async (_, reach) => {
    const { server } = await reach()

    advance(5 * 60_000)

    expect(idleAlert()).not.toBeInTheDocument()
    expect(server.closed).toBe(false)
  })

  it('starts a fresh minute on the winner screen', async () => {
    const { server } = await startAsHost()
    advance(50_000)

    receive(server, gameOver)
    advance(59_000)
    expect(idleAlert()).not.toBeInTheDocument()

    advance(1_000)
    expect(idleAlert()).toBeInTheDocument()
  })

  it('closes when the created game opens its waiting room', async () => {
    const { server } = await submitForm()
    advance(60_000)
    expect(idleAlert()).toBeInTheDocument()

    receive(server, { type: 'game_created', game })

    expect(idleAlert()).not.toBeInTheDocument()
    advance(5 * 60_000)
    expect(screen.getByText('Waiting for players...')).toBeInTheDocument()
    expect(server.closed).toBe(false)
  })

  it('closes when the joined game starts right away', async () => {
    const { server } = await submitJoinForm()
    advance(60_000)
    expect(idleAlert()).toBeInTheDocument()

    const started: GameSummary = { ...duelWithAna, status: 'playing' }
    act(() => {
      server.simulateMessage({ type: 'game_joined', game: started })
      server.simulateMessage({ type: 'game_started', state: opening })
    })

    expect(idleAlert()).not.toBeInTheDocument()
    advance(5 * 60_000)
    expect(turnBar()).toBeInTheDocument()
    expect(server.closed).toBe(false)
  })
})

const IDLE_MESSAGE = 'You were disconnected for inactivity.'

function expectIdleLobby() {
  expect(screen.getByText(IDLE_MESSAGE)).toBeInTheDocument()
  expect(screen.queryByText("Can't reach the server.")).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  expect(createGameButton()).toBeDisabled()
}

describe('App idle disconnect', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('disconnects after 20 seconds without a reaction', async () => {
    const { server, user } = renderLobby()
    await user.click(createGameButton())
    advance(60_000)

    advance(19_000)
    expect(server.closed).toBe(false)
    advance(1_000)

    expect(server.closed).toBe(true)
    expect(idleAlert()).not.toBeInTheDocument()
    expectIdleLobby()
  })

  it('does not reconnect on its own after an idle disconnect', () => {
    renderLobby()
    advance(80_000)
    const socketCount = FakeWebSocket.instances.length

    advance(10 * 60_000)

    expect(FakeWebSocket.instances).toHaveLength(socketCount)
    expect(idleAlert()).not.toBeInTheDocument()
    expectIdleLobby()
  })

  it('starts a new period once Retry brings the list back', async () => {
    const { user } = renderLobby()
    advance(80_000)
    const socketCount = FakeWebSocket.instances.length

    await user.click(screen.getByRole('button', { name: 'Retry' }))

    expect(FakeWebSocket.instances).toHaveLength(socketCount + 1)
    const retried = FakeWebSocket.latest
    act(() => retried.simulateOpen())
    receiveGames(retried, [game])
    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(screen.queryByText(IDLE_MESSAGE)).not.toBeInTheDocument()

    advance(59_000)
    expect(idleAlert()).not.toBeInTheDocument()
    advance(1_000)
    expect(idleAlert()).toBeInTheDocument()
  })

  it('keeps the connection on "Stay connected"', async () => {
    const { server, user } = renderLobby()
    advance(70_000)

    await user.click(screen.getByRole('button', { name: 'Stay connected' }))

    expect(idleAlert()).not.toBeInTheDocument()
    advance(20_000)
    expect(server.closed).toBe(false)
    expect(createGameButton()).toBeEnabled()
  })
})

describe('App inactivity without a live connection', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('never warns while the games are loading', () => {
    renderApp()
    act(() => FakeWebSocket.latest.simulateOpen())

    advance(5 * 60_000)

    expect(idleAlert()).not.toBeInTheDocument()
    expect(screen.getByText('Loading games...')).toBeInTheDocument()
  })

  it('never warns while the server cannot be reached', () => {
    const { server } = renderLobby()
    act(() => server.simulateServerClose())

    advance(5 * 60_000)

    expect(idleAlert()).not.toBeInTheDocument()
    expectDisconnectedLobby()
  })

  it('cancels the period when the connection is lost', () => {
    const { server } = renderLobby()
    advance(30_000)

    act(() => server.simulateServerClose())
    advance(5 * 60_000)

    expect(idleAlert()).not.toBeInTheDocument()
    expectDisconnectedLobby()
    expect(screen.queryByText(IDLE_MESSAGE)).not.toBeInTheDocument()
  })

  it('closes the alert when the connection is lost', () => {
    const { server } = renderLobby()
    advance(65_000)
    expect(idleAlert()).toBeInTheDocument()

    act(() => server.simulateServerClose())

    expect(idleAlert()).not.toBeInTheDocument()
    expectDisconnectedLobby()
    expect(screen.queryByText(IDLE_MESSAGE)).not.toBeInTheDocument()
    advance(5 * 60_000)
    expect(idleAlert()).not.toBeInTheDocument()
  })
})

const REMOVAL_ALERT = "You'll be removed from the game for inactivity"
const removalAlert = () =>
  screen.queryByRole('alertdialog', { name: REMOVAL_ALERT })
const hereButton = () => screen.getByRole('button', { name: "I'm here" })

describe('App inactivity alert during a game', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  async function alertAna() {
    const app = await startAsPlayer()
    receive(app.server, { type: 'inactivity_alert', seconds: 20 })
    return app
  }

  it('shows the alert with a countdown and a focused "I\'m here"', async () => {
    await alertAna()

    expect(removalAlert()).toHaveTextContent('Removing in 20 s')
    expect(hereButton()).toHaveFocus()
    advance(5_000)
    expect(removalAlert()).toHaveTextContent('Removing in 15 s')
  })

  it('makes the board ignore clicks', async () => {
    const { server } = await alertAna()
    const sent = server.sent.length

    clickCell(2, 3)

    expect(server.sent).toHaveLength(sent)
    expect(turnBar().closest('[inert]')).not.toBeNull()
  })

  it('sends still_here and closes on "I\'m here"', async () => {
    const { server, user } = await alertAna()

    await user.click(hereButton())

    expect(server.sent.at(-1)).toEqual({ type: 'still_here' })
    expect(removalAlert()).not.toBeInTheDocument()
    expect(turnBar().closest('[inert]')).toBeNull()
  })

  it('closes on inactivity_cleared', async () => {
    const { server } = await alertAna()

    receive(server, { type: 'inactivity_cleared' })

    expect(removalAlert()).not.toBeInTheDocument()
  })

  it('stays open when the turn passes', async () => {
    const { server } = await alertAna()
    advance(3_000)

    receive(server, { type: 'turn_timed_out', player: 'Ana' })
    receive(server, { type: 'game_state', state: passed })

    expect(removalAlert()).toHaveTextContent('Removing in 17 s')
  })
})

describe('App player removed for inactivity', () => {
  const ANA_REMOVED = 'Ana was removed for inactivity'

  async function removeAna() {
    const app = await startAsHost()
    receive(app.server, { type: 'player_removed', player: 'Ana' })
    receive(app.server, {
      type: 'game_state',
      state: { ...passed, leftPlayers: ['Ana'] },
    })
    return app
  }

  it('keeps the notice through the state sent with the removal', async () => {
    await removeAna()

    expect(screen.getByText(ANA_REMOVED)).toBeInTheDocument()
  })

  it('drops the notice after the next move', async () => {
    const { server } = await removeAna()

    receive(server, {
      type: 'game_state',
      state: { ...passed, leftPlayers: ['Ana'], lastMove: { row: 2, col: 3 } },
    })

    expect(screen.queryByText(ANA_REMOVED)).not.toBeInTheDocument()
  })
})

describe('App removed from a game for inactivity', () => {
  const REMOVED_MESSAGE = 'You were removed from the game for inactivity.'
  const PLAYER_NOTICE = 'Connection lost, you left the game'

  async function removeMe() {
    const app = await startAsPlayer()
    receive(app.server, { type: 'inactivity_alert', seconds: 20 })
    receive(app.server, { type: 'removed_for_inactivity' })
    act(() => app.server.simulateServerClose())
    return app
  }

  it('closes the alert and shows why the lobby is disconnected', async () => {
    await removeMe()

    expect(removalAlert()).not.toBeInTheDocument()
    expect(screen.getByText(REMOVED_MESSAGE)).toBeInTheDocument()
    expect(screen.queryByText("Can't reach the server.")).not.toBeInTheDocument()
    expect(screen.queryByText(PLAYER_NOTICE)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
    expect(window.sessionStorage).toHaveLength(0)
  })

  it('does not reconnect on its own, and Retry brings the list back', async () => {
    const { user } = await removeMe()
    const socketCount = FakeWebSocket.instances.length

    await user.click(screen.getByRole('button', { name: 'Retry' }))

    expect(FakeWebSocket.instances).toHaveLength(socketCount + 1)
    const retried = FakeWebSocket.latest
    act(() => retried.simulateOpen())
    receiveGames(retried, [game])
    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(screen.queryByText(REMOVED_MESSAGE)).not.toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
  })

  it('still reports a plain lost connection during play', async () => {
    const { server } = await startAsPlayer()

    act(() => server.simulateServerClose())

    expectDisconnectedLobby()
    expect(screen.getByRole('alert').textContent).toBe(PLAYER_NOTICE)
    expect(screen.queryByText(REMOVED_MESSAGE)).not.toBeInTheDocument()
  })
})

describe('App wait alert', () => {
  const WAIT_ALERT = 'Your game is still waiting for players'
  const WAIT_EXPIRED_MESSAGE = 'Your game was closed because you did not answer.'
  const HOST_NOTICE = 'Connection lost, the game was removed'
  const roomy: GameSummary = { ...game, maxPlayers: 3 }
  const roomyWithAna = withPlayers(roomy, ana)

  const waitAlert = () =>
    screen.queryByRole('alertdialog', { name: WAIT_ALERT })
  const inAlert = (name: string) =>
    within(screen.getByRole('alertdialog', { name: WAIT_ALERT })).queryByRole(
      'button',
      { name },
    )
  const sentTypes = (server: FakeWebSocket) =>
    server.sent.map((message) => (message as { type: string }).type)

  /** Wait as the host of a 3-seat game, with Ana or alone, and get alerted. */
  async function alertHost(withAna = true) {
    const app = await submitForm()
    receive(app.server, { type: 'game_created', game: roomy })
    if (withAna) receive(app.server, { type: 'game_updated', game: roomyWithAna })
    receive(app.server, { type: 'wait_alert', seconds: 60 })
    return app
  }

  it('opens the alert over the waiting screen', async () => {
    await alertHost()

    expect(waitAlert()).toHaveTextContent('Closing in 60 s')
    expect(inAlert('Keep waiting')).toHaveFocus()
    expect(
      screen.getByText('Waiting for players...').closest('[inert]'),
    ).not.toBeNull()
  })

  it('offers "Start now" in the alert as players join', async () => {
    const { server } = await alertHost(false)
    expect(inAlert('Start now')).toBeNull()

    receive(server, { type: 'game_updated', game: roomyWithAna })

    expect(inAlert('Start now')).toBeEnabled()
  })

  it('sends keep_waiting, closes the alert and then offers "Start now"', async () => {
    const { server, user } = await alertHost()

    await user.click(inAlert('Keep waiting')!)

    expect(server.sent.at(-1)).toEqual({ type: 'keep_waiting' })
    expect(waitAlert()).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start now' })).toBeEnabled()
  })

  it('sends start_game once from the waiting screen', async () => {
    const { server, user } = await alertHost()
    await user.click(inAlert('Keep waiting')!)
    receive(server, { type: 'wait_cleared' })
    const start = screen.getByRole('button', { name: 'Start now' })

    await user.click(start)
    await user.click(start)

    expect(sentTypes(server).filter((t) => t === 'start_game')).toHaveLength(1)
    expect(start).toBeDisabled()
  })

  it('starts the game from the alert', async () => {
    const { server, user } = await alertHost()

    await user.click(inAlert('Start now')!)
    await user.click(inAlert('Start now')!)
    receive(server, {
      type: 'game_updated',
      game: { ...roomyWithAna, maxPlayers: 2, status: 'playing' },
    })
    receive(server, { type: 'game_started', state: opening })

    expect(sentTypes(server).filter((t) => t === 'start_game')).toHaveLength(1)
    expect(waitAlert()).not.toBeInTheDocument()
    expect(turnBar()).toBeInTheDocument()
  })

  it('closes the alert when the game fills up', async () => {
    const { server } = await alertHost()

    receive(server, { type: 'game_started', state: opening })

    expect(waitAlert()).not.toBeInTheDocument()
    expect(turnBar()).toBeInTheDocument()
  })

  it('re-enables the alert without "Start now" after not_enough_players', async () => {
    const { server, user } = await alertHost()
    await user.click(inAlert('Start now')!)
    expect(inAlert('Keep waiting')).toBeDisabled()

    receive(server, { type: 'game_updated', game: roomy })
    receive(server, { type: 'error', code: 'not_enough_players' })

    expect(inAlert('Start now')).toBeNull()
    expect(inAlert('Keep waiting')).toBeEnabled()
    expect(inAlert('Cancel game')).toBeEnabled()
  })

  it('cancels the game from the alert, with no notice', async () => {
    const { server, user } = await alertHost()

    await user.click(inAlert('Cancel game')!)

    expect(server.sent.at(-1)).toEqual({ type: 'cancel_game' })
    expect(waitAlert()).not.toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  async function expireWait() {
    const app = await alertHost()
    receive(app.server, { type: 'wait_expired' })
    act(() => app.server.simulateServerClose())
    return app
  }

  it('shows why the lobby is disconnected after an unanswered alert', async () => {
    await expireWait()

    expect(waitAlert()).not.toBeInTheDocument()
    expect(screen.getByText(WAIT_EXPIRED_MESSAGE)).toBeInTheDocument()
    expect(screen.queryByText("Can't reach the server.")).not.toBeInTheDocument()
    expect(screen.queryByText(HOST_NOTICE)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
  })

  it('shows no lost-game notice after a refresh either', async () => {
    refresh(await expireWait())

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('brings the list back on Retry', async () => {
    const { user } = await expireWait()

    await user.click(screen.getByRole('button', { name: 'Retry' }))
    const retried = FakeWebSocket.latest
    act(() => retried.simulateOpen())
    receiveGames(retried, [game])

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(screen.queryByText(WAIT_EXPIRED_MESSAGE)).not.toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
  })
})

describe('App against the AI', () => {
  const aiGame: GameSummary = {
    name: 'vs-ai-0123456789abcdef0123456789abcdef',
    maxPlayers: 2,
    boardWidth: 8,
    boardHeight: 8,
    timer: 'none',
    status: 'playing',
    players: [
      { name: 'Esteban', color: 'red', ai: false },
      { name: 'AI (Medium)', color: 'blue', ai: true },
    ],
  }
  const aiOpening = makeState({
    turnOrder: ['AI (Medium)', 'Esteban'],
    currentPlayer: 'AI (Medium)',
    scores: { 'AI (Medium)': 0, Esteban: 0 },
    endProposalsLeft: { 'AI (Medium)': 0, Esteban: 2 },
  })

  function renderAILobby() {
    const app = renderApp()
    const server = FakeWebSocket.latest
    act(() => server.simulateOpen())
    receive(server, { type: 'games_list', games: [], aiAvailable: true })
    return { ...app, server }
  }

  async function submitAIForm() {
    const app = renderAILobby()
    await app.user.click(button('Play vs AI'))
    await app.user.type(screen.getByLabelText('Your name'), 'Esteban')
    await app.user.click(screen.getByRole('radio', { name: 'Red' }))
    await app.user.click(button('Start'))
    return app
  }

  it('hides "Play vs AI" when the server has no AI', () => {
    renderLobby()

    expect(
      screen.queryByRole('button', { name: 'Play vs AI' }),
    ).not.toBeInTheDocument()
  })

  it('opens the form without sending anything', async () => {
    const { server, user } = renderAILobby()
    const sent = server.sent.length

    await user.click(button('Play vs AI'))

    expect(screen.getByRole('heading', { name: 'Play vs AI' })).toBeInTheDocument()
    expect(server.sent).toHaveLength(sent)
  })

  it('sends create_ai_game and locks the form until the answer', async () => {
    const { server } = await submitAIForm()

    expect(server.sent.at(-1)).toEqual({
      type: 'create_ai_game',
      username: 'Esteban',
      color: 'red',
      difficulty: 'medium',
      boardWidth: 8,
      boardHeight: 8,
      timer: 'none',
    })
    expect(button('Start')).toBeDisabled()
    expect(button('Cancel')).toBeDisabled()
  })

  it('shows a server error on the form and unlocks it', async () => {
    const { server } = await submitAIForm()

    receive(server, { type: 'error', code: 'ai_unavailable' })

    expect(
      screen.getByText('Games against the AI are not available right now.'),
    ).toBeInTheDocument()
    expect(button('Start')).toBeEnabled()
  })

  it('cancels back to the lobby without sending anything', async () => {
    const { server, user } = renderAILobby()
    await user.click(button('Play vs AI'))
    const sent = server.sent.length

    await user.click(button('Cancel'))

    expect(button('Play vs AI')).toBeEnabled()
    expect(server.sent).toHaveLength(sent)
  })

  it('opens the game screen with the AI among the players', async () => {
    const { server } = await submitAIForm()

    receive(server, { type: 'game_started', state: aiOpening, game: aiGame })

    const list = screen.getByRole('list', { name: 'Players' })
    const aiRow = within(list).getByText('AI (Medium)').closest('li')!
    expect(aiRow.querySelector('.swatch')).toHaveClass('color-blue')
    expect(within(list).getByText('Esteban')).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Play vs AI' }),
    ).not.toBeInTheDocument()
  })

  it('shows the winner screen and closes it as for other games', async () => {
    const { server, user } = await submitAIForm()
    receive(server, { type: 'game_started', state: aiOpening, game: aiGame })

    receive(server, {
      type: 'game_over',
      winners: ['AI (Medium)'],
      scores: { 'AI (Medium)': 3, Esteban: 1 },
      reason: 'board_full',
      board: aiOpening.board,
    })
    expect(
      screen.getByRole('heading', { name: 'AI (Medium) wins!' }),
    ).toBeInTheDocument()
    await user.click(button('Close'))

    expect(button('Play vs AI')).toBeEnabled()
  })

  it('keeps "Play vs AI" disabled, not hidden, after the connection is lost', () => {
    const { server } = renderAILobby()

    act(() => server.simulateServerClose())

    expect(button('Play vs AI')).toBeDisabled()
  })
})

describe('App how to play', () => {
  const howToPlayButton = () => button('How to play')
  const guideNav = () => screen.getByRole('navigation', { name: 'Guide' })

  it('opens the guide from the lobby and sends nothing', async () => {
    const { server, user } = renderLobby()
    const sentBefore = [...server.sent]

    await user.click(howToPlayButton())

    expect(screen.getByRole('heading', { name: 'How to play' })).toBeInTheDocument()
    expect(server.sent).toEqual(sentBefore)
  })

  it('sends nothing while the user moves through the guide', async () => {
    const { server, user } = renderLobby()
    const sentBefore = [...server.sent]
    await user.click(howToPlayButton())

    await user.click(button('Start'))
    await user.click(within(guideNav()).getByRole('button', { name: 'Next' }))
    await user.click(screen.getByRole('button', { name: 'Leave game' }))

    expect(server.sent).toEqual(sentBefore)
    expect(FakeWebSocket.instances.filter((socket) => !socket.closed)).toEqual([
      server,
    ])
  })

  it('goes back to the lobby', async () => {
    const { user } = renderLobby()
    await user.click(howToPlayButton())

    await user.click(button('Back to lobby'))

    expect(createGameButton()).toBeEnabled()
  })

  it('keeps the lobby list updated meanwhile', async () => {
    const { server, user } = renderLobby()
    await user.click(howToPlayButton())

    receiveGames(server, [game])
    await user.click(button('Back to lobby'))

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
  })

  it('works while disconnected and opens no connection', async () => {
    const { server, user } = renderLobby()
    act(() => server.simulateServerClose())
    const socketCount = FakeWebSocket.instances.length

    await user.click(howToPlayButton())
    await user.click(button('Start'))

    expect(screen.getByTestId('turn-bar')).toBeInTheDocument()
    expect(FakeWebSocket.instances).toHaveLength(socketCount)
  })

  it('stays in the guide when the connection is lost', async () => {
    const { server, user } = renderLobby()
    await user.click(howToPlayButton())
    await user.click(button('Start'))

    act(() => server.simulateServerClose())

    expect(screen.getByTestId('turn-bar')).toBeInTheDocument()
    await user.click(within(guideNav()).getByRole('button', { name: 'Index' }))
    await user.click(button('Back to lobby'))
    expectDisconnectedLobby()
  })

  it('keeps the lobby in reach of a server error', async () => {
    const { server, user } = renderLobby()
    await user.click(howToPlayButton())

    receive(server, { type: 'error', code: 'game_not_found' })

    expect(screen.getByRole('heading', { name: 'How to play' })).toBeInTheDocument()
  })
})

describe('App how to play and inactivity', () => {
  // Timeouts stay real: Testing Library and userEvent wait on them.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  async function openVotingScene() {
    const app = renderLobby()
    await app.user.click(button('How to play'))
    await app.user.click(button('Voting to end'))
    return app
  }

  it('shows the alert after one minute without input, with countdowns running', async () => {
    await openVotingScene()

    advance(59_000)
    expect(idleAlert()).not.toBeInTheDocument()
    advance(1_000)

    expect(idleAlert()).toBeInTheDocument()
  })

  it('closes the connection but keeps the user in the guide', async () => {
    const { server, user } = await openVotingScene()
    advance(60_000)

    advance(20_000)

    expect(server.closed).toBe(true)
    expect(idleAlert()).not.toBeInTheDocument()
    expect(
      screen.getByRole('heading', { level: 2, name: 'Voting to end' }),
    ).toBeInTheDocument()
    await user.click(
      within(screen.getByRole('navigation', { name: 'Guide' })).getByRole(
        'button',
        { name: 'Index' },
      ),
    )
    await user.click(button('Back to lobby'))
    expectIdleLobby()
  })
})
