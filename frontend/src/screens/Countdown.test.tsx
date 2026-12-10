import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Countdown } from './Countdown'

describe('Countdown', () => {
  it.each(['clock-time', 'seconds'] as const)(
    'renders its text in a "countdown %s" box',
    (size) => {
      render(<Countdown size={size}>9</Countdown>)

      expect(screen.getByText('9')).toHaveClass('countdown', size)
    },
  )

  it('passes extra classes through', () => {
    render(
      <Countdown size="clock-time" className="clock running">
        0:30
      </Countdown>,
    )

    expect(screen.getByText('0:30')).toHaveClass(
      'countdown',
      'clock-time',
      'clock',
      'running',
    )
  })

  it('passes other attributes through', () => {
    render(
      <Countdown size="clock-time" aria-hidden="true">
        (5.0)
      </Countdown>,
    )

    expect(screen.getByText('(5.0)')).toHaveAttribute('aria-hidden', 'true')
  })
})
