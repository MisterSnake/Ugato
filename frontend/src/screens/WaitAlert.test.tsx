import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { WaitAlert } from './WaitAlert'

interface Options {
  canStart?: boolean
  pending?: boolean
}

function renderAlert({ canStart = true, pending = false }: Options = {}) {
  const handlers = {
    onKeepWaiting: vi.fn(),
    onStartNow: vi.fn(),
    onCancel: vi.fn(),
  }
  render(
    <div>
      <p>Behind the alert</p>
      <WaitAlert
        alert={{ seconds: 60 }}
        canStart={canStart}
        pending={pending}
        {...handlers}
      />
    </div>,
  )
  return handlers
}

const button = (name: string) => screen.getByRole('button', { name })
const dialog = () =>
  screen.getByRole('alertdialog', {
    name: 'Your game is still waiting for players',
  })

describe('WaitAlert', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('is a modal alert dialog with a countdown from 60', () => {
    renderAlert()

    expect(dialog()).toHaveAttribute('aria-modal', 'true')
    expect(dialog()).toHaveTextContent('Closing in 60 s')
  })

  it('shows the seconds in a fixed-width box, described by the dialog', () => {
    renderAlert()

    expect(screen.getByText('60')).toHaveClass('countdown', 'seconds')
    expect(dialog()).toHaveAccessibleDescription('Closing in 60 s')
  })

  it('focuses "Keep waiting" and offers "Cancel game"', () => {
    renderAlert()

    expect(button('Keep waiting')).toHaveFocus()
    expect(button('Cancel game')).toBeEnabled()
  })

  it('shows "Start now" with 2 or more players', () => {
    renderAlert({ canStart: true })

    expect(button('Start now')).toBeEnabled()
  })

  it('has no "Start now" while the host is alone', () => {
    renderAlert({ canStart: false })

    expect(screen.queryByRole('button', { name: 'Start now' })).toBeNull()
  })

  it.each([
    ['Keep waiting', 'onKeepWaiting'],
    ['Start now', 'onStartNow'],
    ['Cancel game', 'onCancel'],
  ] as const)('calls its handler when "%s" is clicked', async (name, handler) => {
    const handlers = renderAlert()

    await userEvent.click(button(name))

    expect(handlers[handler]).toHaveBeenCalledOnce()
  })

  it('disables every button while an answer is pending', () => {
    renderAlert({ pending: true })

    for (const name of ['Keep waiting', 'Start now', 'Cancel game']) {
      expect(button(name)).toBeDisabled()
    }
  })

  it('disables every button once the countdown reaches 0', () => {
    vi.useFakeTimers()
    const handlers = renderAlert()

    act(() => vi.advanceTimersByTime(60_000))

    expect(dialog()).toHaveTextContent('Closing in 0 s')
    for (const name of ['Keep waiting', 'Start now', 'Cancel game']) {
      expect(button(name)).toBeDisabled()
    }
    fireEvent.click(button('Keep waiting'))
    expect(handlers.onKeepWaiting).not.toHaveBeenCalled()
  })

  it('is not dismissed by Escape or a click outside', async () => {
    const handlers = renderAlert()

    await userEvent.keyboard('{Escape}')
    await userEvent.click(screen.getByText('Behind the alert'))

    expect(dialog()).toBeInTheDocument()
    expect(handlers.onKeepWaiting).not.toHaveBeenCalled()
    expect(handlers.onCancel).not.toHaveBeenCalled()
  })
})
