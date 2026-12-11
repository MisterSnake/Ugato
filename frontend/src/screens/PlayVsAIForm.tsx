import { useState } from 'react'
import {
  BOARD_MAX_SIZE,
  BOARD_MIN_SIZE,
  DIFFICULTY_LABELS,
  TIMER_LABELS,
  validateAIDraft,
} from '../game/validation'
import type {
  CreateAIGameRequest,
  ErrorField,
  ServerError,
} from '../game/types'
import { ColorField } from './ColorField'
import { ErrorMessage } from './ErrorMessage'
import { ClockIcon, CpuIcon, GridIcon, UserIcon } from './icons'
import { Stepper } from './Stepper'
import { useFieldErrors } from './useFieldErrors'

interface PlayVsAIFormProps {
  onSubmit: (request: CreateAIGameRequest) => void
  onCancel: () => void
  serverError?: ServerError
  /** Set while a submitted request waits for the server's answer. */
  submitting?: boolean
}

export function PlayVsAIForm({
  onSubmit,
  onCancel,
  serverError,
  submitting = false,
}: PlayVsAIFormProps) {
  // Inputs keep their raw text, so a number field can be left empty while typing.
  const [values, setValues] = useState({
    username: '',
    color: '',
    difficulty: 'medium',
    boardWidth: String(BOARD_MIN_SIZE),
    boardHeight: String(BOARD_MIN_SIZE),
    timer: 'none',
  })

  const result = validateAIDraft({
    ...values,
    boardWidth: Number(values.boardWidth),
    boardHeight: Number(values.boardHeight),
  })

  const errors = useFieldErrors(
    'errors' in result ? result.errors : {},
    serverError,
  )
  const { errorProps } = errors

  function setValue(name: keyof typeof values, value: string) {
    setValues((current) => ({ ...current, [name]: value }))
    const field =
      name === 'boardWidth' || name === 'boardHeight' ? 'board' : name
    errors.edit(field)
    // The name may clash with the AI of the new difficulty.
    if (name === 'difficulty') errors.edit('username')
  }

  function errorMessage(field: ErrorField) {
    return <ErrorMessage id={`${field}-error`} code={errors.errorFor(field)} />
  }

  function handleSubmit(event: { preventDefault(): void }) {
    event.preventDefault()
    // A disabled submit button alone does not stop every way of submitting.
    if (submitting) return
    errors.markSubmitted()
    if ('request' in result) onSubmit(result.request)
  }

  return (
    <main className="screen">
      <h1>Play vs AI</h1>
      <form className="card form-card" noValidate onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="username">Your name</label>
          <div className="pill">
            <UserIcon />
            <input
              id="username"
              value={values.username}
              onChange={(event) => setValue('username', event.target.value)}
              onBlur={() => errors.touch('username')}
              {...errorProps('username')}
            />
          </div>
          {errorMessage('username')}
        </div>

        <ColorField
          value={values.color}
          error={errors.errorFor('color')}
          onChange={(color) => setValue('color', color)}
        />

        <fieldset
          className="field segments"
          aria-describedby={errorProps('difficulty')['aria-describedby']}
        >
          <legend>Difficulty</legend>
          <div className="segment-bar">
            {Object.entries(DIFFICULTY_LABELS).map(([difficulty, label]) => (
              <label key={difficulty} className="segment">
                <input
                  type="radio"
                  name="difficulty"
                  value={difficulty}
                  checked={values.difficulty === difficulty}
                  onChange={(event) =>
                    setValue('difficulty', event.target.value)
                  }
                  aria-invalid={errorProps('difficulty')['aria-invalid']}
                />
                <span>
                  {values.difficulty === difficulty && <CpuIcon />}
                  {label}
                </span>
              </label>
            ))}
          </div>
          {errorMessage('difficulty')}
        </fieldset>

        <fieldset
          className="field board-size"
          aria-describedby={errorProps('board')['aria-describedby']}
        >
          <legend>
            Board size <GridIcon />
          </legend>
          <div className="steppers">
            {(['boardWidth', 'boardHeight'] as const).map((name) => (
              <Stepper
                key={name}
                id={name}
                label={name === 'boardWidth' ? 'Board width' : 'Board height'}
                min={BOARD_MIN_SIZE}
                max={BOARD_MAX_SIZE}
                value={values[name]}
                onChange={(value) => setValue(name, value)}
                onBlur={() => errors.touch('board')}
                invalid={errorProps('board')['aria-invalid']}
              />
            ))}
          </div>
          {errorMessage('board')}
        </fieldset>

        <div className="field">
          <label htmlFor="timer">Timer</label>
          <div className="pill select-pill">
            <ClockIcon />
            <select
              id="timer"
              value={values.timer}
              onChange={(event) => setValue('timer', event.target.value)}
              {...errorProps('timer')}
            >
              {Object.entries(TIMER_LABELS).map(([mode, label]) => (
                <option key={mode} value={mode}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          {errorMessage('timer')}
        </div>

        <ErrorMessage code={errors.formError} />

        <div className="actions">
          <button
            type="button"
            className="btn-ghost"
            onClick={onCancel}
            disabled={submitting}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="btn btn-large"
            disabled={submitting}
          >
            Start
          </button>
        </div>
      </form>
    </main>
  )
}
