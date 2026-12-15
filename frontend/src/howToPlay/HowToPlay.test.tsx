import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HowToPlay } from './HowToPlay'

function renderGuide() {
  const onExit = vi.fn()
  const view = render(<HowToPlay onExit={onExit} />)
  return { ...view, onExit, user: userEvent.setup() }
}

afterEach(() => {
  vi.useRealTimers()
  document.title = 'U Cat'
})

const nav = () => screen.getByRole('navigation', { name: 'Guide' })
const navButton = (name: string) => within(nav()).getByRole('button', { name })
const queryNavButton = (name: string) =>
  within(nav()).queryByRole('button', { name })
const button = (name: string) => screen.getByRole('button', { name })
const sceneTitle = () => screen.getByRole('heading', { level: 2 })

async function openScene(
  user: ReturnType<typeof userEvent.setup>,
  title: string,
) {
  await user.click(button(title))
}

describe('the index', () => {
  it('lists the two sections with their scenes in order', () => {
    renderGuide()

    const basics = screen.getByRole('list', { name: 'Basics' })
    const more = screen.getByRole('list', { name: 'More rules' })
    expect(within(basics).getAllByRole('button').map((b) => b.textContent)).toEqual(
      ['A game in action', 'Choosing between Us', 'Winning'],
    )
    expect(within(more).getAllByRole('button').map((b) => b.textContent)).toEqual([
      'Getting ready',
      'Voting to end',
      'Clocks',
      'Leaving and inactivity',
    ])
  })

  it('starts at the first scene', async () => {
    const { user } = renderGuide()

    await user.click(button('Start'))

    expect(sceneTitle()).toHaveTextContent('A game in action')
  })

  it('opens a scene directly', async () => {
    const { user } = renderGuide()

    await openScene(user, 'Voting to end')

    expect(sceneTitle()).toHaveTextContent('Voting to end')
  })

  it('goes back to the lobby', async () => {
    const { user, onExit } = renderGuide()

    await user.click(button('Back to lobby'))

    expect(onExit).toHaveBeenCalledTimes(1)
  })
})

describe('a scene page', () => {
  it('shows the stage, the title, the position, the text and the buttons', async () => {
    const { user, container } = renderGuide()

    await openScene(user, 'Choosing between Us')

    expect(container.querySelector('.how-to-play-stage')).toBeInTheDocument()
    expect(sceneTitle()).toHaveTextContent('Choosing between Us')
    expect(screen.getByText('Basics 2 of 3')).toBeInTheDocument()
    expect(screen.getByText(/One mark can complete two Us/)).toBeInTheDocument()
    for (const name of ['Index', 'Previous', 'Next']) {
      expect(navButton(name)).toBeInTheDocument()
    }
  })

  it('counts the second section on its own', async () => {
    const { user } = renderGuide()

    await openScene(user, 'Voting to end')

    expect(screen.getByText('More rules 2 of 4')).toBeInTheDocument()
  })

  it('keeps the buttons outside the stage', async () => {
    const { user, container } = renderGuide()

    await openScene(user, 'Leaving and inactivity')

    const stage = container.querySelector('.how-to-play-stage')!
    expect(stage.contains(nav())).toBe(false)
    expect(stage.querySelector('.game')).toBeInTheDocument()
  })

  it('moves to the next scene', async () => {
    const { user } = renderGuide()
    await openScene(user, 'A game in action')

    await user.click(navButton('Next'))

    expect(sceneTitle()).toHaveTextContent('Choosing between Us')
  })

  it('moves to the previous scene', async () => {
    const { user } = renderGuide()
    await openScene(user, 'Choosing between Us')

    await user.click(navButton('Previous'))

    expect(sceneTitle()).toHaveTextContent('A game in action')
  })

  it('goes back to the index', async () => {
    const { user } = renderGuide()
    await openScene(user, 'A game in action')

    await user.click(navButton('Index'))

    expect(screen.getByRole('button', { name: 'Start' })).toBeInTheDocument()
  })

  it('opens the index before the first scene of the second section', async () => {
    const { user } = renderGuide()
    await openScene(user, 'Getting ready')

    await user.click(navButton('Previous'))

    expect(screen.getByRole('button', { name: 'Start' })).toBeInTheDocument()
  })

  it('goes back to the lobby from the last scene', async () => {
    const { user, onExit } = renderGuide()
    await openScene(user, 'Leaving and inactivity')
    expect(queryNavButton('Next')).not.toBeInTheDocument()

    await user.click(navButton('Back to lobby'))

    expect(onExit).toHaveBeenCalledTimes(1)
  })

  it('starts a scene from its initial state when it is opened again', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { user } = renderGuide()
    await openScene(user, 'Voting to end')
    await act(() => vi.advanceTimersByTimeAsync(10_000))
    expect(
      screen.getByRole('region', { name: 'Vote to end the game' }),
    ).toHaveTextContent('20 s left')

    await user.click(navButton('Index'))
    await openScene(user, 'Voting to end')

    expect(screen.getByRole('region', { name: 'Vote to end the game' })).toHaveTextContent(
      '30 s left',
    )
  })
})

describe('the checkpoint', () => {
  async function reachCheckpoint(user: ReturnType<typeof userEvent.setup>) {
    await openScene(user, 'Winning')
    await user.click(navButton('Next'))
  }

  it('comes after the last Basics scene', async () => {
    const { user } = renderGuide()

    await reachCheckpoint(user)

    expect(
      screen.getByRole('heading', { name: 'You know enough to play!' }),
    ).toBeInTheDocument()
    for (const name of ['More rules', 'Back to lobby', 'Previous']) {
      expect(button(name)).toBeInTheDocument()
    }
  })

  it('continues to the first of the more rules', async () => {
    const { user } = renderGuide()
    await reachCheckpoint(user)

    await user.click(button('More rules'))

    expect(sceneTitle()).toHaveTextContent('Getting ready')
  })

  it('stops after the basics', async () => {
    const { user, onExit } = renderGuide()
    await reachCheckpoint(user)

    await user.click(button('Back to lobby'))

    expect(onExit).toHaveBeenCalledTimes(1)
  })

  it('goes back to the last Basics scene', async () => {
    const { user } = renderGuide()
    await reachCheckpoint(user)

    await user.click(button('Previous'))

    expect(sceneTitle()).toHaveTextContent('Winning')
  })
})

describe('the page title', () => {
  it('names the guide on every page, even on the turn of the user', async () => {
    const { user } = renderGuide()
    expect(document.title).toBe('How to play - U Cat')

    await user.click(button('Start'))
    expect(screen.getByTestId('turn-bar')).toHaveTextContent('Your turn!')
    expect(document.title).toBe('How to play - U Cat')

    await user.click(navButton('Next'))
    expect(document.title).toBe('How to play - U Cat')
  })

  it('stays the same when a scene changes whose turn it is', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { user } = renderGuide()
    await openScene(user, 'A game in action')

    await act(() => vi.advanceTimersByTimeAsync(5000))

    expect(document.title).toBe('How to play - U Cat')
  })

  it('stays the same when a scene restarts', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { user } = renderGuide()
    await openScene(user, 'Clocks')

    await act(() => vi.advanceTimersByTimeAsync(25_000))

    expect(document.title).toBe('How to play - U Cat')
  })

  it('brings back the previous title on exit', () => {
    document.title = 'U Cat'
    const { unmount } = renderGuide()

    unmount()

    expect(document.title).toBe('U Cat')
  })

  it('brings back the previous title when leaving from a scene', async () => {
    const { user, unmount } = renderGuide()
    await user.click(button('Start'))

    unmount()

    expect(document.title).toBe('U Cat')
  })
})
