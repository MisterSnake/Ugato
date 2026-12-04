import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useIdleDisconnect } from './useIdleDisconnect'

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

function renderIdle(enabled = true) {
  const onExpire = vi.fn()
  const hook = renderHook(
    ({ enabled }) => useIdleDisconnect({ enabled, onExpire }),
    { initialProps: { enabled } },
  )
  return { ...hook, onExpire }
}

function advance(ms: number) {
  act(() => vi.advanceTimersByTime(ms))
}

function dispatch(type: string, target: EventTarget = window) {
  act(() => {
    target.dispatchEvent(new Event(type))
  })
}

describe('useIdleDisconnect', () => {
  it('opens the alert after one minute without input', () => {
    const { result } = renderIdle()

    advance(59_999)
    expect(result.current.alertOpen).toBe(false)

    advance(1)
    expect(result.current.alertOpen).toBe(true)
    expect(result.current.secondsLeft).toBe(20)
  })

  it('counts the seconds left down while the alert is open', () => {
    const { result } = renderIdle()

    advance(65_000)

    expect(result.current.secondsLeft).toBe(15)
  })

  it.each(['pointerdown', 'keydown', 'touchstart', 'wheel', 'scroll'])(
    'restarts the period on %s',
    (type) => {
      const { result } = renderIdle()
      advance(50_000)

      dispatch(type)
      advance(59_000)
      expect(result.current.alertOpen).toBe(false)

      advance(1_000)
      expect(result.current.alertOpen).toBe(true)
    },
  )

  it('counts a scroll inside the page, which does not bubble', () => {
    const { result } = renderIdle()
    advance(50_000)

    dispatch('scroll', document.body)
    advance(50_000)

    expect(result.current.alertOpen).toBe(false)
  })

  it('does not count pointer movement', () => {
    const { result } = renderIdle()
    advance(50_000)

    dispatch('pointermove')
    advance(10_000)

    expect(result.current.alertOpen).toBe(true)
  })

  it('ignores input while the alert is open', () => {
    const { result } = renderIdle()
    advance(60_000)

    dispatch('keydown')
    dispatch('pointerdown')
    advance(5_000)

    expect(result.current.alertOpen).toBe(true)
    expect(result.current.secondsLeft).toBe(15)
  })

  it('closes the alert and starts a new period on stayConnected', () => {
    const { result, onExpire } = renderIdle()
    advance(70_000)

    act(() => result.current.stayConnected())
    expect(result.current.alertOpen).toBe(false)

    advance(59_000)
    expect(result.current.alertOpen).toBe(false)
    advance(1_000)
    expect(result.current.alertOpen).toBe(true)
    expect(onExpire).not.toHaveBeenCalled()
  })

  it('expires once when the alert runs out', () => {
    const { result, onExpire } = renderIdle()

    advance(79_999)
    expect(onExpire).not.toHaveBeenCalled()

    advance(1)
    expect(onExpire).toHaveBeenCalledOnce()
    expect(result.current.alertOpen).toBe(false)

    advance(5 * 60_000)
    expect(onExpire).toHaveBeenCalledOnce()
  })

  it('does nothing while disabled', () => {
    const { result, onExpire } = renderIdle(false)

    advance(5 * 60_000)

    expect(result.current.alertOpen).toBe(false)
    expect(onExpire).not.toHaveBeenCalled()
  })

  it('closes an open alert without expiring when disabled', () => {
    const { result, rerender, onExpire } = renderIdle()
    advance(70_000)

    rerender({ enabled: false })
    expect(result.current.alertOpen).toBe(false)

    advance(5 * 60_000)
    expect(result.current.alertOpen).toBe(false)
    expect(onExpire).not.toHaveBeenCalled()
  })

  it('starts a full period when enabled again', () => {
    const { result, rerender } = renderIdle()
    advance(70_000)
    rerender({ enabled: false })
    advance(30_000)

    rerender({ enabled: true })
    expect(result.current.alertOpen).toBe(false)
    advance(59_999)
    expect(result.current.alertOpen).toBe(false)

    advance(1)
    expect(result.current.alertOpen).toBe(true)
    expect(result.current.secondsLeft).toBe(20)
  })
})
