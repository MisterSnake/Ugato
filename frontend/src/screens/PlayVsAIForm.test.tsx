import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { PlayVsAIForm } from './PlayVsAIForm'

function renderForm(
  overrides: Partial<ComponentProps<typeof PlayVsAIForm>> = {},
) {
  const props = { onSubmit: vi.fn(), onCancel: vi.fn(), ...overrides }
  const view = render(<PlayVsAIForm {...props} />)
  return { ...props, ...view, user: userEvent.setup() }
}

const difficulty = () => screen.getByRole('group', { name: 'Difficulty' })
const start = () => screen.getByRole('button', { name: 'Start' })
const cancel = () => screen.getByRole('button', { name: 'Cancel' })

async function fillName(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Your name'), 'Esteban')
  await user.click(screen.getByRole('radio', { name: 'Red' }))
}

describe('PlayVsAIForm', () => {
  it('defaults to Medium, an 8 x 8 board and no timer', () => {
    renderForm()

    const levels = within(difficulty()).getAllByRole('radio')
    expect(levels.map((radio) => radio.closest('label')?.textContent)).toEqual(
      ['Easy', 'Medium', 'Hard', 'Very Hard'],
    )
    expect(within(difficulty()).getByRole('radio', { name: 'Medium' })).toBeChecked()
    expect(screen.getByLabelText('Board width')).toHaveValue(8)
    expect(screen.getByLabelText('Board height')).toHaveValue(8)
    expect(screen.getByLabelText('Timer')).toHaveValue('none')
  })

  it('sends Very Hard as very_hard', async () => {
    const { onSubmit, user } = renderForm()
    await fillName(user)
    await user.click(screen.getByRole('radio', { name: 'Very Hard' }))

    await user.click(start())

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ difficulty: 'very_hard' }),
    )
  })

  it('sends the typed request', async () => {
    const { onSubmit, user } = renderForm()
    await fillName(user)
    await user.click(screen.getByRole('radio', { name: 'Hard' }))
    await user.selectOptions(screen.getByLabelText('Timer'), 'fast')

    await user.click(start())

    expect(onSubmit).toHaveBeenCalledExactlyOnceWith({
      username: 'Esteban',
      color: 'red',
      difficulty: 'hard',
      boardWidth: 8,
      boardHeight: 8,
      timer: 'fast',
    })
  })

  it('blocks the submission while a rule fails, and says why', async () => {
    const { onSubmit, user } = renderForm()

    await user.click(start())

    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByText(/Your name must be/)).toBeInTheDocument()
    expect(screen.getByText('Choose a color.')).toBeInTheDocument()
  })

  it("rejects the AI player's own name", async () => {
    const { onSubmit, user } = renderForm()
    await user.type(screen.getByLabelText('Your name'), 'ai (medium)')
    await user.click(screen.getByRole('radio', { name: 'Red' }))

    await user.click(start())

    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Your name')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
  })

  it('locks both buttons while waiting for the server', () => {
    renderForm({ submitting: true })

    expect(start()).toBeDisabled()
    expect(cancel()).toBeDisabled()
  })

  it("shows a server error on its field", () => {
    renderForm({ serverError: { field: 'username', code: 'username_taken' } })

    expect(screen.getByLabelText('Your name')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(
      screen.getByText('That name is already used in this game.'),
    ).toBeInTheDocument()
  })

  it('shows a server error about no field on the form', () => {
    renderForm({ serverError: { code: 'ai_unavailable' } })

    expect(
      screen.getByText('Games against the AI are not available right now.'),
    ).toBeInTheDocument()
  })

  it('cancels through its handler', async () => {
    const { onCancel, onSubmit, user } = renderForm()

    await user.click(cancel())

    expect(onCancel).toHaveBeenCalledOnce()
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
