import type { Section } from './types'

export type Target =
  | { kind: 'index' }
  | { kind: 'checkpoint' }
  | { kind: 'lobby' }
  | { kind: 'scene'; index: number }

interface Sectioned {
  section: Section
}

const SECTION_LABELS: Record<Section, string> = {
  basics: 'Basics',
  more: 'More rules',
}

// The positions in `scenes` of the scenes of one section, in order.
function indexesOf(scenes: Sectioned[], section: Section): number[] {
  return scenes.flatMap((scene, index) => (scene.section === section ? [index] : []))
}

/** Where a scene stands in its own section, such as "Basics 3 of 6". */
export function sectionPosition(scenes: Sectioned[], index: number): string {
  const section = scenes[index].section
  const place = indexesOf(scenes, section).indexOf(index) + 1
  const total = indexesOf(scenes, section).length
  return `${SECTION_LABELS[section]} ${place} of ${total}`
}

/** Where "Previous" and "Next" lead from a scene. */
export function sceneNav(
  scenes: Sectioned[],
  index: number,
): { previous: Target; next: Target } {
  const section = scenes[index].section
  const mine = indexesOf(scenes, section)
  const place = mine.indexOf(index)
  const previous: Target =
    place === 0 ? { kind: 'index' } : { kind: 'scene', index: mine[place - 1] }
  const next: Target =
    place < mine.length - 1
      ? { kind: 'scene', index: mine[place + 1] }
      : section === 'basics'
        ? { kind: 'checkpoint' }
        : { kind: 'lobby' }
  return { previous, next }
}

/** Where the checkpoint after the basics leads. */
export function checkpointNav(scenes: Sectioned[]): {
  more: Target
  previous: Target
  lobby: Target
} {
  return {
    more: { kind: 'scene', index: indexesOf(scenes, 'more')[0] },
    previous: { kind: 'scene', index: indexesOf(scenes, 'basics').at(-1)! },
    lobby: { kind: 'lobby' },
  }
}
