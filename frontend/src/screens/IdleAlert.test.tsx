import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { IdleAlert } from './IdleAlert'

function renderAlert(secondsLeft = 20) {
  const onStay = vi.fn()
  render(<IdleAlert secondsLeft={secondsLeft} onStay={onStay} />)
  return { onStay }
}

const stayButton = () => screen.getByRole('button', { name: 'Stay connected' })

describe('IdleAlert', () => {
  it('is a modal alert dialog about inactivity', () => {
    renderAlert()

    const dialog = screen.getByRole('alertdialog', {
      name: "You'll be disconnected for inactivity",
    })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
  })

  it.each([20, 7, 1])('shows the %i seconds left', (secondsLeft) => {
    renderAlert(secondsLeft)

    expect(screen.getByRole('alertdialog')).toHaveTextContent(
      `Disconnecting in ${secondsLeft} s`,
    )
  })

  it('shows the seconds in a fixed-width box', () => {
    renderAlert(7)

    expect(screen.getByText('7')).toHaveClass('countdown', 'seconds')
    expect(screen.getByRole('alertdialog')).toHaveAccessibleDescription(
      'Disconnecting in 7 s',
    )
  })

  it('focuses "Stay connected" when it opens', () => {
    renderAlert()

    expect(stayButton()).toHaveFocus()
  })

  it('calls onStay when "Stay connected" is clicked', async () => {
    const { onStay } = renderAlert()

    await userEvent.click(stayButton())

    expect(onStay).toHaveBeenCalledOnce()
  })

  describe('with its own texts', () => {
    function renderConfigured() {
      const onStay = vi.fn()
      render(
        <IdleAlert
          secondsLeft={12}
          onStay={onStay}
          title="You'll be removed from the game for inactivity"
          countdownLabel="Removing in"
          buttonLabel="I'm here"
        />,
      )
      return { onStay }
    }

    const hereButton = () => screen.getByRole('button', { name: "I'm here" })

    it('shows the given title, countdown and button', () => {
      renderConfigured()

      const dialog = screen.getByRole('alertdialog', {
        name: "You'll be removed from the game for inactivity",
      })
      expect(dialog).toHaveTextContent('Removing in 12 s')
      expect(dialog).not.toHaveTextContent('Disconnecting')
      expect(hereButton()).toBeInTheDocument()
    })

    it('shows its seconds in a fixed-width box', () => {
      renderConfigured()

      expect(screen.getByText('12')).toHaveClass('countdown', 'seconds')
      expect(screen.getByRole('alertdialog')).toHaveAccessibleDescription(
        'Removing in 12 s',
      )
    })

    it('focuses its button and calls onStay when it is clicked', async () => {
      const { onStay } = renderConfigured()
      expect(hereButton()).toHaveFocus()

      await userEvent.click(hereButton())

      expect(onStay).toHaveBeenCalledOnce()
    })
  })
})
