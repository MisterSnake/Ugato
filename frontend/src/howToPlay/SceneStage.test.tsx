import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FakeResizeObserver } from '../test/FakeResizeObserver'
import { useMouse, useTouch } from '../test/mouseInput'
import { SceneStage } from './SceneStage'
import { SCENES } from './scenes'

function renderScene(title: string, options: { fakeTimers?: boolean } = {}) {
  if (options.fakeTimers) vi.useFakeTimers({ shouldAdvanceTime: false })
  const scene = SCENES.find((candidate) => candidate.title === title)!
  const view = render(<SceneStage scene={scene} />)
  const user = options.fakeTimers
    ? userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    : userEvent.setup()
  return { ...view, user }
}

afterEach(() => vi.useRealTimers())

const button = (name: string) => screen.getByRole('button', { name })
const board = () => screen.getByTestId('board')
const resize = () => act(() => FakeResizeObserver.resize(160, 120))
const cellAt = (row: number, col: number) =>
  document.querySelector<HTMLElement>(`[data-row="${row}"][data-col="${col}"]`)!

describe('SceneStage content', () => {
  it('shows the real game screen', () => {
    renderScene('A game in action')

    expect(screen.getByTestId('turn-bar')).toHaveTextContent('Your turn!')
    expect(board()).toBeInTheDocument()
  })

  it('shows the real winner screen', () => {
    renderScene('Winning')

    expect(screen.getByRole('heading', { name: 'You win!' })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Final scores' })).toBeInTheDocument()
  })

  it('shows the inactivity alert inside the stage', () => {
    const { container } = renderScene('Leaving and inactivity')

    expect(button("I'm here")).toBeInTheDocument()
    expect(container.contains(button("I'm here"))).toBe(true)
  })
})

describe('SceneStage choosing a U', () => {
  const disabled = () => document.querySelectorAll('.cell.disabled')
  const turnBar = () => screen.getByTestId('turn-bar')

  it('scores the U that is shown when the user confirms', async () => {
    const { user } = renderScene('Choosing between Us')
    expect(disabled()).toHaveLength(0)

    await user.click(button('Confirm'))

    expect(disabled()).toHaveLength(5)
    expect(document.querySelectorAll('.cell.anim-u')).toHaveLength(5)
    // The first U holds (1, 2), which the second does not.
    expect(cellAt(1, 2)).toHaveClass('disabled')
    expect(cellAt(3, 3)).not.toHaveClass('disabled')
    expect(turnBar()).toHaveTextContent("Ana's turn")
    expect(screen.getByRole('list', { name: 'Players' })).toHaveTextContent(
      'You score 1',
    )
    expect(screen.getByText('+1')).toBeInTheDocument()
    expect(document.querySelector('.scores li.score-highlight')).not.toBeNull()
  })

  it('scores the second U after moving to it', async () => {
    const { user } = renderScene('Choosing between Us')

    await user.click(button('Next'))
    await user.click(button('Confirm'))

    expect(disabled()).toHaveLength(5)
    expect(cellAt(3, 3)).toHaveClass('disabled')
    expect(cellAt(1, 2)).not.toHaveClass('disabled')
  })

  it('offers the choice again after a while', () => {
    renderScene('Choosing between Us', { fakeTimers: true })
    fireEvent.click(button('Confirm'))
    expect(disabled()).toHaveLength(5)

    act(() => vi.advanceTimersByTime(6000))

    expect(disabled()).toHaveLength(0)
    expect(turnBar()).toHaveTextContent('Choose your U')
    expect(screen.queryByText('+1')).not.toBeInTheDocument()
  })
})

describe('SceneStage bare scene', () => {
  it('marks the stage of the simulated game so its extra buttons are hidden', () => {
    const { container } = renderScene('A game in action')

    expect(container.querySelector('.how-to-play-stage')).toHaveClass('bare')
  })

  it('does the same for "Choosing between Us", keeping its own buttons', () => {
    const { container } = renderScene('Choosing between Us')

    expect(container.querySelector('.how-to-play-stage')).toHaveClass('bare')
    for (const name of ['Previous', 'Next', 'Confirm']) {
      expect(screen.getByRole('button', { name })).toBeInTheDocument()
    }
  })

  it.each(['Getting ready', 'Clocks', 'Leaving and inactivity'])(
    'does the same for "%s"',
    (title) => {
      const { container } = renderScene(title)
      const stage = container.querySelector('.how-to-play-stage')

      expect(stage).toHaveClass('bare')
      expect(stage).not.toHaveClass('with-propose')
    },
  )

  it('keeps "Propose ending" only in the voting scene', () => {
    const { container } = renderScene('Voting to end')
    const stage = container.querySelector('.how-to-play-stage')

    expect(stage).toHaveClass('bare', 'with-propose')
    expect(
      screen.getByRole('button', { name: /^Propose ending/ }),
    ).toBeInTheDocument()
  })
})

describe('SceneStage actions', () => {
  it('does not mark a cell on a mouse click', async () => {
    const { user } = renderScene('A game in action')

    await user.click(cellAt(0, 0))

    expect(cellAt(0, 0)).toHaveAccessibleName('Row 1, column 1, empty')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent('Your turn!')
  })

  it.each([
    ['A game in action', 'Propose ending (2 left)'],
    ['Voting to end', 'End game'],
    ['Getting ready', 'I am ready'],
    ['Winning', 'Close'],
    ['Voting to end', 'Keep playing'],
  ])('keeps the scene "%s" open on "%s"', async (title, name) => {
    const { user, container } = renderScene(title)

    await user.click(button(name))

    expect(container).not.toBeEmptyDOMElement()
    // The overlay answers a press by itself, as in a game: it stays open.
    if (name === 'I am ready') {
      expect(screen.getByRole('region', { name: 'Preparation' })).toBeInTheDocument()
    } else expect(button(name)).toBeInTheDocument()
  })

  it('still zooms the board', async () => {
    const { user } = renderScene('A game in action')
    resize()
    const fitted = board().style.transform

    await user.click(button('+'))

    expect(board().style.transform).not.toBe(fitted)
  })

  describe('with a mouse', () => {
    beforeEach(useMouse)
    afterEach(useTouch)

    it('shows no zoom buttons', () => {
      renderScene('A game in action')

      for (const name of ['-', 'Fit', '+']) {
        expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
      }
    })

    it('zooms with the wheel', () => {
      renderScene('A game in action')
      resize()
      const fitted = board().style.transform

      fireEvent.wheel(screen.getByTestId('board-area'), {
        deltaY: -100,
        clientX: 80,
        clientY: 60,
      })

      expect(board().style.transform).not.toBe(fitted)
    })

    it('fits again with the "0" key', () => {
      renderScene('A game in action')
      resize()
      const fitted = board().style.transform
      fireEvent.wheel(screen.getByTestId('board-area'), { deltaY: -100 })

      fireEvent.keyDown(window, { key: '0' })

      expect(board().style.transform).toBe(fitted)
    })

    it('starts "A game in action" fitted when it is visited again', () => {
      const first = renderScene('A game in action')
      resize()
      const fitted = board().style.transform
      fireEvent.wheel(screen.getByTestId('board-area'), { deltaY: -100 })
      expect(board().style.transform).not.toBe(fitted)
      first.unmount()

      renderScene('A game in action')
      resize()

      expect(board().style.transform).toBe(fitted)
    })
  })

  it('keeps the "+" button on touch', () => {
    renderScene('A game in action')

    expect(button('+')).toBeInTheDocument()
  })

  it('still moves between candidate Us', async () => {
    const { user } = renderScene('Choosing between Us')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent(
      'Choose your U (1 of 2)',
    )

    await user.click(button('Next'))

    expect(screen.getByTestId('turn-bar')).toHaveTextContent(
      'Choose your U (2 of 2)',
    )
  })

  it('does not let a touch selection mark a cell', () => {
    renderScene('A game in action')
    fireEvent.pointerDown(cellAt(1, 1), { pointerId: 1, pointerType: 'touch', button: 0 })
    fireEvent.pointerUp(cellAt(1, 1), { pointerId: 1, pointerType: 'touch', button: 0 })
    const mark = screen.queryByRole('button', { name: 'Mark' })
    if (mark) fireEvent.click(mark)

    expect(cellAt(1, 1)).toHaveAccessibleName('Row 2, column 2, empty')
  })
})

describe('SceneStage simulated game', () => {
  const caption = () => screen.getByRole('status')
  const play = (ms: number) => act(() => vi.advanceTimersByTime(ms))
  const players = () => screen.getByRole('list', { name: 'Players' })

  it('starts on the turn of the user with a short caption', () => {
    renderScene('A game in action', { fakeTimers: true })

    expect(caption()).toHaveTextContent('Your turn: mark a cell')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent('Your turn!')
  })

  it('plays the user, then Ana and Luis, by itself', () => {
    renderScene('A game in action', { fakeTimers: true })

    play(gameSteps()[0].ms)
    expect(caption()).toHaveTextContent('You mark a cell')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent("Ana's turn")
    expect(document.querySelectorAll('.cell.anim-mark')).toHaveLength(1)

    play(1800)
    expect(caption()).toHaveTextContent('Ana marks a cell')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent("Luis's turn")

    play(1200)
    expect(caption()).toHaveTextContent('Luis marks a cell')
    expect(screen.getByTestId('turn-bar')).toHaveTextContent('Your turn!')
  })

  const gameSteps = () =>
    SCENES.find((scene) => scene.title === 'A game in action')!.steps!
  // Plays every step before the one at `index`, one at a time so each renders.
  const playUntil = (index: number) => {
    for (const step of gameSteps().slice(0, index)) play(step.ms)
  }
  const scoringIndexes = () =>
    gameSteps().flatMap((step, index) => (step.scored ? [index] : []))

  it('makes the point scored unmistakable', () => {
    renderScene('A game in action', { fakeTimers: true })
    expect(screen.queryByText('+1')).not.toBeInTheDocument()

    playUntil(scoringIndexes()[0])

    expect(caption()).toHaveTextContent('A U! You score 1 point')
    expect(screen.getByText('+1')).toBeInTheDocument()
    expect(screen.getByText('You scored!')).toBeInTheDocument()
    expect(document.querySelectorAll('.cell.anim-u')).toHaveLength(5)
    expect(document.querySelectorAll('.cell.disabled')).toHaveLength(5)
    expect(players()).toHaveTextContent('You score 1')
  })

  it('highlights the row of the score while the point is shown', () => {
    renderScene('A game in action', { fakeTimers: true })
    const highlighted = () =>
      document.querySelectorAll('.scores li.score-highlight')
    const [first] = scoringIndexes()

    playUntil(first - 1)
    expect(highlighted()).toHaveLength(0)
    play(gameSteps()[first - 1].ms)

    expect(highlighted()).toHaveLength(1)
    expect(highlighted()[0]).toHaveTextContent('You score 1')

    play(gameSteps()[first].ms)
    expect(highlighted()).toHaveLength(0)
  })

  it('shows no point before the U is formed', () => {
    renderScene('A game in action', { fakeTimers: true })

    playUntil(scoringIndexes()[0] - 1)

    expect(screen.queryByText('+1')).not.toBeInTheDocument()
    expect(players()).toHaveTextContent('You score 0')
  })

  it('goes on after the first point and shows Luis scoring', () => {
    renderScene('A game in action', { fakeTimers: true })

    playUntil(scoringIndexes()[1])

    expect(caption()).toHaveTextContent('Luis scores: a U facing left')
    expect(screen.getByText('Luis scored!')).toBeInTheDocument()
    expect(players()).toHaveTextContent('You score 1')
    expect(players()).toHaveTextContent('Luis score 1')
    expect(
      document.querySelector('.scores li.score-highlight'),
    ).toHaveTextContent('Luis score 1')
    expect(document.querySelectorAll('.cell.disabled')).toHaveLength(10)
  })

  it('keeps the same board on screen when it plays again', () => {
    renderScene('A game in action', { fakeTimers: true })
    const before = board()

    for (const step of gameSteps()) play(step.ms)

    expect(board()).toBe(before)
  })

  it('plays again from the start when it ends', () => {
    renderScene('A game in action', { fakeTimers: true })
    const { steps } = SCENES.find((scene) => scene.title === 'A game in action')!

    for (const step of steps!) play(step.ms)

    expect(caption()).toHaveTextContent('Your turn: mark a cell')
    expect(screen.queryByText('+1')).not.toBeInTheDocument()
  })
})

describe('SceneStage restart', () => {
  const voteSeconds = () => screen.getByRole('region', { name: 'Vote to end the game' })

  it('restarts the scene when its countdown reaches zero', () => {
    renderScene('Voting to end', { fakeTimers: true })
    act(() => vi.advanceTimersByTime(10_000))
    expect(voteSeconds()).toHaveTextContent('20 s left')

    act(() => vi.advanceTimersByTime(20_000))

    expect(voteSeconds()).toHaveTextContent('30 s left')
  })

  it('resets the zoom the user set', () => {
    renderScene('Voting to end', { fakeTimers: true })
    resize()
    const fitted = board().style.transform
    fireEvent.click(button('+'))
    expect(board().style.transform).not.toBe(fitted)

    act(() => vi.advanceTimersByTime(30_000))
    resize()

    expect(board().style.transform).toBe(fitted)
  })

  it('keeps restarting while the scene stays open', () => {
    renderScene('Voting to end', { fakeTimers: true })

    // One second at a time, so each restart renders before the next begins.
    for (let second = 0; second < 65; second++) {
      act(() => vi.advanceTimersByTime(1000))
    }

    expect(voteSeconds()).toHaveTextContent('25 s left')
  })

  it('does not restart a scene without countdowns', () => {
    renderScene('Winning', { fakeTimers: true })

    expect(vi.getTimerCount()).toBe(0)
  })

  it('leaves no timer behind once unmounted', () => {
    const { unmount } = renderScene('Voting to end', { fakeTimers: true })

    unmount()

    expect(vi.getTimerCount()).toBe(0)
  })
})
