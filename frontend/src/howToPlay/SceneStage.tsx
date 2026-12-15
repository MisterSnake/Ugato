import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { GameScreen } from '../screens/GameScreen'
import { InactivityAlert } from '../screens/InactivityAlert'
import { WinnerScreen } from '../screens/WinnerScreen'
import { GUIDE_TITLE } from './guideTitle'
import { sceneLifetimeMs } from './sceneLifetime'
import type { Scene } from './types'

// Everything that would message the server does nothing in the guide.
const NOOP = () => {}

interface SceneStageProps {
  scene: Scene
}

/**
 * The real game screen in a scene's situation. Its countdowns run, and when the
 * shortest one ends the scene starts over, so none is left showing zero.
 */
export function SceneStage({ scene }: SceneStageProps) {
  const [run, setRun] = useState(0)
  const lifetime = sceneLifetimeMs(scene)
  const stageRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (lifetime === null) return
    const timeout = setTimeout(() => setRun((current) => current + 1), lifetime)
    return () => clearTimeout(timeout)
  }, [lifetime, run])

  return (
    <div
      className={[
        'how-to-play-stage',
        scene.bare && 'bare',
        scene.showPropose && 'with-propose',
      ]
        .filter(Boolean)
        .join(' ')}
      ref={stageRef}
    >
      <SceneRun key={`${scene.id}-${run}`} scene={scene} stageRef={stageRef} />
    </div>
  )
}

function SceneRun({
  scene,
  stageRef,
}: SceneStageProps & { stageRef: RefObject<HTMLDivElement | null> }) {
  const { show, steps } = scene
  const [step, setStep] = useState(0)
  // The candidate the user confirmed, in a scene that lets them choose.
  const [chosen, setChosen] = useState<number | null>(null)
  const outcome = chosen === null ? undefined : scene.outcomes?.[chosen]
  const current = outcome ?? steps?.[step]
  const scorer = current?.scored

  useEffect(() => {
    if (!outcome) return
    const timeout = setTimeout(() => setChosen(null), outcome.ms)
    return () => clearTimeout(timeout)
  }, [outcome])

  useEffect(() => {
    if (!steps) return
    // After the last step it plays again, without remounting the game screen,
    // which would flash its board unfitted while it measures its area.
    const next = step >= steps.length - 1 ? 0 : step + 1
    const timeout = setTimeout(() => setStep(next), steps[step].ms)
    return () => clearTimeout(timeout)
  }, [steps, step])

  // Marks the row of whoever has just scored in the player list. GameScreen
  // does not set a class on its rows, so the mark survives its re-renders.
  useEffect(() => {
    if (!scorer) return
    const rows = stageRef.current?.querySelectorAll('.scores li') ?? []
    const row = [...rows].find(
      (item) => item.querySelector('.player-name')?.textContent === scorer,
    )
    row?.classList.add('score-highlight')
    return () => row?.classList.remove('score-highlight')
  }, [scorer, stageRef])

  // After GameScreen's own effect, which names the page after the turn.
  useEffect(() => {
    document.title = GUIDE_TITLE
  })

  if (show.kind === 'winner') {
    return (
      <WinnerScreen
        gameOver={show.gameOver}
        players={scene.players}
        me={scene.me}
        onClose={NOOP}
      />
    )
  }

  return (
    <>
      {current && (
        <p role="status" className="how-to-play-step">
          {current.caption}
        </p>
      )}
      <GameScreen
        state={current?.state ?? show.state}
        players={scene.players}
        me={scene.me}
        failedVote={show.failedVote}
        timedOut={show.timedOut}
        removed={show.removed}
        onMark={NOOP}
        onChoose={(index) => scene.outcomes && setChosen(index)}
        onPropose={NOOP}
        onVote={NOOP}
        onReady={NOOP}
        onLeave={NOOP}
      />
      {show.inactivityAlert && (
        <InactivityAlert alert={show.inactivityAlert} onAnswer={NOOP} />
      )}
      {current?.scored && (
        <p aria-hidden="true" className="how-to-play-score">
          <span className="how-to-play-score-points">+1</span>
          {current.scored === scene.me ? 'You scored!' : `${current.scored} scored!`}
        </p>
      )}
    </>
  )
}
