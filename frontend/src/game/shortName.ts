const MAX_LENGTH = 10

/**
 * A name of at most 10 characters, for the game screen's player list: a
 * longer one keeps its first 9 and ends in "…". It counts code points, so an
 * emoji is not cut in half.
 */
export function shortName(name: string): string {
  const chars = Array.from(name)
  if (chars.length <= MAX_LENGTH) return name
  return `${chars.slice(0, MAX_LENGTH - 1).join('')}…`
}
