import { describe, expect, it } from 'vitest'
import { shortName } from './shortName'

describe('shortName', () => {
  it.each(['Bandido', 'Bandido123'])('keeps "%s" unchanged', (name) => {
    expect(shortName(name)).toBe(name)
  })

  it('cuts a long name to 9 characters and an ellipsis', () => {
    expect(shortName('estebanmunozga190')).toBe('estebanmu…')
  })

  it('counts an emoji as one character', () => {
    expect(shortName('🐱🐱🐱🐱🐱🐱🐱🐱🐱🐱🐱')).toBe('🐱🐱🐱🐱🐱🐱🐱🐱🐱…')
  })

  it('keeps a 10-character name with an emoji unchanged', () => {
    expect(shortName('Bandido12🐱')).toBe('Bandido12🐱')
  })
})
