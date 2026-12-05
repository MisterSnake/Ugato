import type { ComponentProps } from 'react'

interface CountdownProps extends ComponentProps<'span'> {
  /**
   * The box it takes: `clock-time` fits a clock up to "0:00" in bold, and
   * `seconds` fits two digits.
   */
  size: 'clock-time' | 'seconds'
}

/**
 * A ticking number in a box of fixed width, so the elements around it do not
 * move as it changes.
 */
export function Countdown({ size, className, ...props }: CountdownProps) {
  const classes = ['countdown', size, className].filter(Boolean).join(' ')
  return <span className={classes} {...props} />
}
