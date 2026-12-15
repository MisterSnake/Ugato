import { describe, expect, it } from 'vitest'
import { checkpointNav, sceneNav, sectionPosition } from './sceneNav'

const scenes = [
  { section: 'basics' as const },
  { section: 'basics' as const },
  { section: 'more' as const },
  { section: 'more' as const },
]

describe('sectionPosition', () => {
  it('counts a scene within its own section', () => {
    expect(sectionPosition(scenes, 0)).toBe('Basics 1 of 2')
    expect(sectionPosition(scenes, 1)).toBe('Basics 2 of 2')
    expect(sectionPosition(scenes, 2)).toBe('More rules 1 of 2')
    expect(sectionPosition(scenes, 3)).toBe('More rules 2 of 2')
  })
})

describe('sceneNav', () => {
  it('goes to the next and previous scene of the same section', () => {
    expect(sceneNav(scenes, 1).previous).toEqual({ kind: 'scene', index: 0 })
    expect(sceneNav(scenes, 2).next).toEqual({ kind: 'scene', index: 3 })
  })

  it('opens the index before the first scene of a section', () => {
    expect(sceneNav(scenes, 0).previous).toEqual({ kind: 'index' })
    expect(sceneNav(scenes, 2).previous).toEqual({ kind: 'index' })
  })

  it('opens the checkpoint after the last Basics scene', () => {
    expect(sceneNav(scenes, 1).next).toEqual({ kind: 'checkpoint' })
  })

  it('goes back to the lobby after the last scene', () => {
    expect(sceneNav(scenes, 3).next).toEqual({ kind: 'lobby' })
  })
})

describe('checkpointNav', () => {
  it('offers more rules, the lobby and the last Basics scene', () => {
    expect(checkpointNav(scenes)).toEqual({
      more: { kind: 'scene', index: 2 },
      previous: { kind: 'scene', index: 1 },
      lobby: { kind: 'lobby' },
    })
  })
})
