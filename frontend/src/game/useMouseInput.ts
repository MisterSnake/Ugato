import { useSyncExternalStore } from 'react'

const MOUSE_QUERY = '(hover: hover) and (pointer: fine)'

function subscribe(onChange: () => void): () => void {
  if (typeof window.matchMedia !== 'function') return () => {}
  const query = window.matchMedia(MOUSE_QUERY)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

function getSnapshot(): boolean {
  return (
    typeof window.matchMedia === 'function' &&
    window.matchMedia(MOUSE_QUERY).matches
  )
}

/** Whether the primary input is a mouse. Touch where it cannot be told. */
export function useMouseInput(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, () => false)
}
