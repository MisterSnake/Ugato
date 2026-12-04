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

  it('focuses "Stay connected" when it opens', () => {
    renderAlert()

    expect(stayButton()).toHaveFocus()
  })

  it('calls onStay when "Stay connected" is clicked', async () => {
    const { onStay } = renderAlert()

    await userEvent.click(stayButton())

    expect(onStay).toHaveBeenCalledOnce()
  })
})
