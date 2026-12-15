import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import type { GameSummary, LobbyState } from '../game/types'
import { HomeScreen } from './HomeScreen'

const emptyLobby: LobbyState = { status: 'ready', games: [] }

function renderHome(
  overrides: Partial<ComponentProps<typeof HomeScreen>> = {},
) {
  const props = {
    lobby: emptyLobby,
    onCreateGame: vi.fn(),
    onHowToPlay: vi.fn(),
    onRetry: vi.fn(),
    onJoin: vi.fn(),
    ...overrides,
  }
  render(<HomeScreen {...props} />)
  return props
}

const twoGames: LobbyState = {
  status: 'ready',
  games: [
    {
      name: 'Partida 1',
      maxPlayers: 2,
      boardWidth: 12,
      boardHeight: 10,
      timer: 'none',
      status: 'waiting',
      players: [{ name: 'Esteban', color: 'red' }],
    },
    {
      name: 'Duel',
      maxPlayers: 4,
      boardWidth: 20,
      boardHeight: 15,
      timer: 'none',
      status: 'waiting',
      players: [{ name: 'Ana', color: 'blue' }],
    },
  ],
}

const createGameButton = () =>
  screen.getByRole('button', { name: 'Create game' })

describe('HomeScreen how to play', () => {
  const howToPlayButton = () =>
    screen.getByRole('button', { name: 'How to play' })

  it('opens the guide', async () => {
    const { onHowToPlay } = renderHome()

    await userEvent.click(howToPlayButton())

    expect(onHowToPlay).toHaveBeenCalledOnce()
  })

  it('sits below "Create game", apart from the game buttons', () => {
    renderHome()

    expect(
      createGameButton().compareDocumentPosition(howToPlayButton()) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(howToPlayButton().parentElement).not.toBe(
      createGameButton().parentElement,
    )
  })

  it.each([
    ['connecting', { status: 'connecting', games: [] } as LobbyState],
    ['disconnected', { status: 'disconnected', games: [] } as LobbyState],
  ])('stays enabled while %s', (_name, lobby) => {
    renderHome({ lobby })

    expect(howToPlayButton()).toBeEnabled()
    expect(createGameButton()).toBeDisabled()
  })
})

describe('HomeScreen', () => {
  it('offers to create a game', async () => {
    const { onCreateGame } = renderHome()

    await userEvent.click(createGameButton())

    expect(onCreateGame).toHaveBeenCalledOnce()
  })

  it('shows the brand name', () => {
    renderHome()

    expect(screen.getByRole('heading', { name: 'U Cat' })).toBeInTheDocument()
  })

  it('shows no notice by default', () => {
    renderHome()

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the notice it receives', () => {
    renderHome({ notice: 'Something happened' })

    expect(screen.getByRole('alert')).toHaveTextContent('Something happened')
  })

  it('shows that games are loading while connecting', () => {
    renderHome({ lobby: { status: 'connecting', games: [] } })

    expect(screen.getByText('Loading games...')).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
  })

  it('says so when there are no games', () => {
    renderHome()

    expect(screen.getByText('No games yet. Create one!')).toBeInTheDocument()
    expect(createGameButton()).toBeEnabled()
    expect(screen.queryByText('Loading games...')).not.toBeInTheDocument()
  })

  it('offers to retry when disconnected', async () => {
    const { onRetry } = renderHome({
      lobby: { status: 'disconnected', games: [] },
    })

    expect(screen.getByText("Can't reach the server.")).toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
    expect(
      screen.queryByText('No games yet. Create one!'),
    ).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('says when the user was disconnected for inactivity', async () => {
    const { onRetry } = renderHome({
      lobby: { status: 'disconnected', reason: 'idle', games: [] },
    })

    expect(
      screen.getByText('You were disconnected for inactivity.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText("Can't reach the server."),
    ).not.toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('says when the game was closed after an unanswered wait alert', () => {
    renderHome({
      lobby: { status: 'disconnected', reason: 'wait_expired', games: [] },
    })

    expect(
      screen.getByText('Your game was closed because you did not answer.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText("Can't reach the server."),
    ).not.toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
  })

  it('says when the user was removed from a game for inactivity', async () => {
    const { onRetry } = renderHome({
      lobby: { status: 'disconnected', reason: 'removed', games: [] },
    })

    expect(
      screen.getByText('You were removed from the game for inactivity.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText("Can't reach the server."),
    ).not.toBeInTheDocument()
    expect(createGameButton()).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('does not blame inactivity for a lost connection', () => {
    renderHome({ lobby: { status: 'disconnected', games: [] } })

    expect(
      screen.queryByText('You were disconnected for inactivity.'),
    ).not.toBeInTheDocument()
  })

  it('puts "Create game" above the "Open games" list', () => {
    renderHome({ lobby: twoGames })

    const heading = screen.getByRole('heading', { name: 'Open games' })

    expect(createGameButton().compareDocumentPosition(heading)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
  })

  it('lists each game in the given order', () => {
    renderHome({ lobby: twoGames })

    const [first, second, ...rest] = screen.getAllByRole('listitem')

    expect(rest).toEqual([])
    for (const text of ['Partida 1', 'Esteban (Red)', '1 / 2', '12 x 10']) {
      expect(within(first).getByText(text)).toBeInTheDocument()
    }
    for (const text of ['Duel', 'Ana (Blue)', '1 / 4', '20 x 15']) {
      expect(within(second).getByText(text)).toBeInTheDocument()
    }
    expect(
      screen.queryByText('No games yet. Create one!'),
    ).not.toBeInTheDocument()
  })

  it('offers to join a game with room', async () => {
    const { onJoin } = renderHome({ lobby: twoGames })
    const [row] = screen.getAllByRole('listitem')

    await userEvent.click(within(row).getByRole('button', { name: 'Join' }))

    expect(onJoin).toHaveBeenCalledExactlyOnceWith('Partida 1')
    expect(within(row).queryByText('In progress')).not.toBeInTheDocument()
  })

  const inProgress: GameSummary = {
    name: 'Duel',
    maxPlayers: 2,
    boardWidth: 8,
    boardHeight: 8,
    timer: 'none',
    status: 'playing',
    players: [
      { name: 'Esteban', color: 'red' },
      { name: 'Ana', color: 'blue' },
    ],
  }

  it('shows the timer of a waiting game next to its board size', () => {
    const [partida] = twoGames.games
    renderHome({
      lobby: { status: 'ready', games: [{ ...partida, timer: 'fast' }] },
    })
    const row = within(screen.getByRole('listitem'))

    expect(row.getByText('12 x 10')).toBeInTheDocument()
    expect(row.getByText('Fast 10-5')).toBeInTheDocument()
  })

  it('says that a game in progress has no timer', () => {
    renderHome({ lobby: { status: 'ready', games: [inProgress] } })

    expect(screen.getByText('No timer')).toBeInTheDocument()
  })

  it('marks a game in progress and offers no way to join it', () => {
    renderHome({ lobby: { status: 'ready', games: [inProgress] } })
    const row = screen.getByRole('listitem')

    for (const text of ['Duel', 'Esteban (Red)', '2 / 2', '8 x 8']) {
      expect(within(row).getByText(text)).toBeInTheDocument()
    }
    expect(within(row).getByText('In progress')).toBeInTheDocument()
    expect(within(row).queryByRole('button')).not.toBeInTheDocument()
  })

  it('shows the first remaining player of a game whose host left', () => {
    const hostLeft: GameSummary = {
      ...inProgress,
      name: 'Partida 1',
      maxPlayers: 3,
      players: [
        { name: 'Ana', color: 'blue' },
        { name: 'Luis', color: 'green' },
      ],
    }
    renderHome({ lobby: { status: 'ready', games: [hostLeft] } })
    const row = screen.getByRole('listitem')

    expect(within(row).getByText('Ana (Blue)')).toBeInTheDocument()
    expect(within(row).getByText('2 / 3')).toBeInTheDocument()
    expect(within(row).getByText('In progress')).toBeInTheDocument()
    expect(within(row).queryByRole('button')).not.toBeInTheDocument()
  })

  it('tells games in progress apart from waiting ones', () => {
    const [waiting] = twoGames.games
    renderHome({
      lobby: { status: 'ready', games: [waiting, inProgress] },
    })
    const [waitingRow, playingRow] = screen.getAllByRole('listitem')

    expect(playingRow).toHaveClass('playing')
    expect(waitingRow).not.toHaveClass('playing')
  })

  it('highlights the player count of a full game', () => {
    const [waiting] = twoGames.games
    renderHome({
      lobby: { status: 'ready', games: [waiting, inProgress] },
    })

    expect(screen.getByText('2 / 2')).toHaveClass('full')
    expect(screen.getByText('1 / 2')).not.toHaveClass('full')
  })

  it("shows a swatch in the host's color", () => {
    renderHome({ lobby: twoGames })

    expect(
      screen.getByText('Esteban (Red)').querySelector('.swatch'),
    ).toHaveClass('color-red')
  })

  it('does nothing when a row is clicked outside its button', async () => {
    const { onCreateGame, onRetry, onJoin } = renderHome({ lobby: twoGames })
    const before = document.body.innerHTML

    await userEvent.click(screen.getByText('Partida 1'))
    await userEvent.click(screen.getByText('12 x 10'))

    expect(onJoin).not.toHaveBeenCalled()
    expect(onCreateGame).not.toHaveBeenCalled()
    expect(onRetry).not.toHaveBeenCalled()
    expect(document.body.innerHTML).toBe(before)
  })
})

describe('HomeScreen against the AI', () => {
  const playVsAI = () => screen.queryByRole('button', { name: 'Play vs AI' })

  it('shows "Play vs AI" when the mode is available', () => {
    renderHome({ lobby: { ...emptyLobby, aiAvailable: true } })

    expect(playVsAI()).toBeEnabled()
  })

  it('hides "Play vs AI" when the mode is unavailable', () => {
    renderHome({ lobby: { ...emptyLobby, aiAvailable: false } })

    expect(playVsAI()).not.toBeInTheDocument()
  })

  it('disables "Play vs AI" while disconnected, like "Create game"', () => {
    renderHome({
      lobby: { status: 'disconnected', games: [], aiAvailable: true },
    })

    expect(playVsAI()).toBeDisabled()
    expect(createGameButton()).toBeDisabled()
  })

  it('opens the form through its handler', async () => {
    const onPlayVsAI = vi.fn()
    renderHome({ lobby: { ...emptyLobby, aiAvailable: true }, onPlayVsAI })

    await userEvent.click(playVsAI()!)

    expect(onPlayVsAI).toHaveBeenCalledOnce()
  })

  const vsAI: GameSummary = {
    name: 'vs-ai-0123456789abcdef0123456789abcdef',
    maxPlayers: 2,
    boardWidth: 10,
    boardHeight: 8,
    timer: 'normal',
    status: 'playing',
    players: [
      { name: 'Esteban', color: 'red', ai: false },
      { name: 'AI (Hard)', color: 'blue', ai: true },
    ],
  }

  it('draws a game against the AI as "vs AI", without a join button or its id', () => {
    renderHome({ lobby: { status: 'ready', games: [vsAI] } })

    const row = screen.getByRole('listitem')
    for (const text of [
      'vs AI',
      'Esteban (Red)',
      'AI (Hard) (Blue)',
      '10 x 8',
      'Normal 30-10',
      'In progress',
    ]) {
      expect(within(row).getByText(text)).toBeInTheDocument()
    }
    expect(within(row).queryByRole('button')).not.toBeInTheDocument()
    expect(row).not.toHaveTextContent(vsAI.name)
  })

  it("lists each AI player of a game against several", () => {
    const game: GameSummary = {
      ...vsAI,
      players: [
        ...vsAI.players,
        { name: 'AI (Easy)', color: 'green', ai: true },
      ],
    }
    renderHome({ lobby: { status: 'ready', games: [game] } })

    const row = screen.getByRole('listitem')
    expect(within(row).getByText('AI (Hard) (Blue)')).toBeInTheDocument()
    expect(within(row).getByText('AI (Easy) (Green)')).toBeInTheDocument()
  })

  it('keeps the ordinary row for a game with several users', () => {
    const game: GameSummary = {
      ...vsAI,
      name: 'Partida 1',
      players: [...vsAI.players, { name: 'Ana', color: 'green', ai: false }],
    }
    renderHome({ lobby: { status: 'ready', games: [game] } })

    expect(screen.getByText('Partida 1')).toBeInTheDocument()
    expect(screen.queryByText('vs AI')).not.toBeInTheDocument()
  })
})
