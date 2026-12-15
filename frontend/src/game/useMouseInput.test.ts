import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useMouseInput } from './useMouseInput'

const QUERY = '(hover: hover) and (pointer: fine)'

/** A `matchMedia` whose only query, the mouse one, is controlled by the test. */
function mockMatchMedia(initial: boolean) {
  let matches = initial
  const listeners = new Set<() => void>()
  const queries: string[] = []
  window.matchMedia = vi.fn((query: string) => {
    queries.push(query)
    return {
      get matches() {
        return query === QUERY && matches
      },
      addEventListener: (_: string, listener: () => void) =>
        listeners.add(listener),
      removeEventListener: (_: string, listener: () => void) =>
        listeners.delete(listener),
    }
  }) as unknown as typeof window.matchMedia
  return {
    queries,
    listeners,
    set(next: boolean) {
      matches = next
      for (const listener of [...listeners]) listener()
    },
  }
}

afterEach(() => {
  // @ts-expect-error jsdom has no matchMedia, which is the default under test.
  delete window.matchMedia
})

describe('useMouseInput', () => {
  it('reports a mouse when the primary input hovers and is fine', () => {
    const media = mockMatchMedia(true)

    const { result } = renderHook(useMouseInput)

    expect(result.current).toBe(true)
    expect(media.queries).toContain(QUERY)
  })

  it('reports touch when the query does not match', () => {
    mockMatchMedia(false)

    const { result } = renderHook(useMouseInput)

    expect(result.current).toBe(false)
  })

  it('reports touch when matchMedia is missing', () => {
    const { result } = renderHook(useMouseInput)

    expect(result.current).toBe(false)
  })

  it('follows the query when it changes', () => {
    const media = mockMatchMedia(false)
    const { result } = renderHook(useMouseInput)

    act(() => media.set(true))
    expect(result.current).toBe(true)

    act(() => media.set(false))
    expect(result.current).toBe(false)
  })

  it('stops listening on unmount', () => {
    const media = mockMatchMedia(true)
    const { unmount } = renderHook(useMouseInput)
    expect(media.listeners.size).toBe(1)

    unmount()

    expect(media.listeners.size).toBe(0)
  })
})
