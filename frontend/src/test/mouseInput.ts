/** Makes the primary input a mouse, as `matchMedia` reports it. */
export function useMouse() {
  window.matchMedia = ((query: string) => ({
    matches: query === '(hover: hover) and (pointer: fine)',
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as unknown as typeof window.matchMedia
}

/** Back to the default under jsdom, which has no `matchMedia`: touch. */
export function useTouch() {
  // @ts-expect-error jsdom has no matchMedia, so removing it is the default.
  delete window.matchMedia
}
