import { useEffect, useState } from 'react'
import { GUIDE_TITLE } from './guideTitle'
import { SceneStage } from './SceneStage'
import { checkpointNav, sceneNav, sectionPosition } from './sceneNav'
import type { Target } from './sceneNav'
import { SCENES } from './scenes'
import type { Section } from './types'

type Page =
  | { kind: 'index' }
  | { kind: 'checkpoint' }
  | { kind: 'scene'; index: number }

const SECTIONS: { section: Section; title: string }[] = [
  { section: 'basics', title: 'Basics' },
  { section: 'more', title: 'More rules' },
]

interface HowToPlayProps {
  /** Leaves the guide, back to the lobby. */
  onExit: () => void
}

/** The guide to the rules. It never touches the socket. */
export function HowToPlay({ onExit }: HowToPlayProps) {
  const [page, setPage] = useState<Page>({ kind: 'index' })

  function go(target: Target) {
    if (target.kind === 'lobby') onExit()
    else setPage(target)
  }

  return (
    <>
      {renderPage()}
      <GuideTitle />
    </>
  )

  function renderPage() {
    switch (page.kind) {
      case 'index':
        return (
          <Index onOpen={(index) => go({ kind: 'scene', index })} onExit={onExit} />
        )
      case 'checkpoint':
        return <Checkpoint onGo={go} />
      case 'scene':
        return <ScenePage index={page.index} onGo={go} />
    }
  }
}

/**
 * Names the page. It comes after the page in the tree, so on exit it restores
 * the title last, after the game screen has put back the one it found.
 */
function GuideTitle() {
  useEffect(() => {
    const previous = document.title
    document.title = GUIDE_TITLE
    return () => {
      document.title = previous
    }
  }, [])
  return null
}

interface IndexProps {
  onOpen: (index: number) => void
  onExit: () => void
}

function Index({ onOpen, onExit }: IndexProps) {
  return (
    <main className="screen how-to-play-index">
      <h1>How to play</h1>
      {SECTIONS.map(({ section, title }) => (
        <section key={section} className="card">
          <h2>{title}</h2>
          <ul aria-label={title} className="how-to-play-scenes">
            {SCENES.map((scene, index) =>
              scene.section === section ? (
                <li key={scene.id}>
                  <button type="button" className="btn-ghost" onClick={() => onOpen(index)}>
                    {scene.title}
                  </button>
                </li>
              ) : null,
            )}
          </ul>
        </section>
      ))}
      <div className="guide-actions">
        <button type="button" className="btn btn-large" onClick={() => onOpen(0)}>
          Start
        </button>
        <button type="button" className="btn btn-ghost" onClick={onExit}>
          Back to lobby
        </button>
      </div>
    </main>
  )
}

function Checkpoint({ onGo }: { onGo: (target: Target) => void }) {
  const nav = checkpointNav(SCENES)
  return (
    <main className="screen">
      <h1>You know enough to play!</h1>
      <p>The rest of the rules cover getting ready, votes, clocks and leaving.</p>
      <div className="guide-actions">
        <button type="button" className="btn btn-large" onClick={() => onGo(nav.more)}>
          More rules
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onGo(nav.lobby)}>
          Back to lobby
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onGo(nav.previous)}>
          Previous
        </button>
      </div>
    </main>
  )
}

interface ScenePageProps {
  index: number
  onGo: (target: Target) => void
}

function ScenePage({ index, onGo }: ScenePageProps) {
  const scene = SCENES[index]
  const { previous, next } = sceneNav(SCENES, index)

  return (
    <div className="how-to-play">
      <SceneStage key={scene.id} scene={scene} />
      <footer className="how-to-play-caption">
        <p className="how-to-play-position">{sectionPosition(SCENES, index)}</p>
        <h2>{scene.title}</h2>
        <p>{scene.text}</p>
        <nav aria-label="Guide" className="actions">
          <button type="button" className="btn-ghost" onClick={() => onGo({ kind: 'index' })}>
            Index
          </button>
          <button type="button" className="btn-ghost" onClick={() => onGo(previous)}>
            Previous
          </button>
          <button type="button" className="btn" onClick={() => onGo(next)}>
            {next.kind === 'lobby' ? 'Back to lobby' : 'Next'}
          </button>
        </nav>
      </footer>
    </div>
  )
}
