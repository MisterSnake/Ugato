import { isAgainstAI } from '../game/againstAI'
import type { GameSummary, LobbyState, Player } from '../game/types'
import { TIMER_LABELS } from '../game/validation'
import { colorLabel } from './colorLabel'
import { CpuIcon, GamepadIcon, GridIcon, LockIcon } from './icons'

// What the disconnected lobby says, by why the connection was closed.
const DISCONNECTED_MESSAGES: Record<
  NonNullable<LobbyState['reason']> | 'lost',
  string
> = {
  idle: 'You were disconnected for inactivity.',
  removed: 'You were removed from the game for inactivity.',
  wait_expired: 'Your game was closed because you did not answer.',
  lost: "Can't reach the server.",
}

interface HomeScreenProps {
  lobby: LobbyState
  onCreateGame: () => void
  /** Opens the "Play vs AI" form. The button only shows when the mode is on. */
  onPlayVsAI?: () => void
  onJoin: (gameName: string) => void
  /** Opens the guide to the rules. It needs no connection. */
  onHowToPlay: () => void
  onRetry: () => void
  notice?: string
}

export function HomeScreen({
  lobby,
  onCreateGame,
  onPlayVsAI,
  onJoin,
  onHowToPlay,
  onRetry,
  notice,
}: HomeScreenProps) {
  const disconnected = lobby.status !== 'ready'
  return (
    <main className="screen">
      <h1 className="logo">U Cat</h1>
      {notice && (
        <p role="alert" className="notice">
          {notice}
        </p>
      )}
      <div className="home-actions">
        <button
          type="button"
          className="btn btn-large"
          onClick={onCreateGame}
          disabled={disconnected}
        >
          Create game
        </button>
        {/* Kept from the last games_list, so a lost connection only disables it. */}
        {lobby.aiAvailable && (
          <button
            type="button"
            className="btn btn-large"
            onClick={onPlayVsAI}
            disabled={disconnected}
          >
            Play vs AI
          </button>
        )}
      </div>
      <p className="home-help">
        <button type="button" className="btn btn-ghost" onClick={onHowToPlay}>
          How to play
        </button>
      </p>
      <h2 className="section-title">
        Open games
        <GridIcon />
      </h2>
      <OpenGames lobby={lobby} onJoin={onJoin} onRetry={onRetry} />
    </main>
  )
}

function OpenGames({
  lobby,
  onJoin,
  onRetry,
}: Pick<HomeScreenProps, 'lobby' | 'onJoin' | 'onRetry'>) {
  switch (lobby.status) {
    case 'connecting':
      return <p>Loading games...</p>
    case 'disconnected':
      return (
        <>
          <p>{DISCONNECTED_MESSAGES[lobby.reason ?? 'lost']}</p>
          <button type="button" onClick={onRetry}>
            Retry
          </button>
        </>
      )
    case 'ready':
      if (lobby.games.length === 0) return <p>No games yet. Create one!</p>
      return (
        <ul className="games">
          {lobby.games.map((game) =>
            // Game names, internal ids included, are unique, so they work as keys.
            isAgainstAI(game) ? (
              <AIGameRow key={game.name} game={game} />
            ) : (
              <GameRow key={game.name} game={game} onJoin={onJoin} />
            ),
          )}
        </ul>
      )
  }
}

function GameRow({
  game,
  onJoin,
}: {
  game: GameSummary
  onJoin: HomeScreenProps['onJoin']
}) {
  const [host] = game.players
  const playing = game.status === 'playing'
  const full = game.players.length >= game.maxPlayers

  return (
    <li className={playing ? 'card playing' : 'card'}>
      <div className="game-name">
        {playing ? <LockIcon /> : <GamepadIcon />}
        <strong>{game.name}</strong>
      </div>
      <dl>
        <dt>Host</dt>
        <dd>
          {`${host.name} (${colorLabel(host.color)})`}
          <span aria-hidden="true" className={`swatch color-${host.color}`} />
        </dd>
        <dt>Players</dt>
        <dd
          className={full ? 'full' : undefined}
        >{`${game.players.length} / ${game.maxPlayers}`}</dd>
        <dt>Board</dt>
        <dd>{`${game.boardWidth} x ${game.boardHeight}`}</dd>
        <dt>Timer</dt>
        <dd>{TIMER_LABELS[game.timer]}</dd>
      </dl>
      {playing ? (
        <p className="in-progress">
          In progress
          <LockIcon />
        </p>
      ) : (
        <button type="button" onClick={() => onJoin(game.name)}>
          Join
        </button>
      )}
    </li>
  )
}

function PlayerName({ player }: { player: Player }) {
  return (
    <dd>
      {`${player.name} (${colorLabel(player.color)})`}
      <span aria-hidden="true" className={`swatch color-${player.color}`} />
    </dd>
  )
}

// A game against the AI cannot be joined, and its name is an internal id.
function AIGameRow({ game }: { game: GameSummary }) {
  const user = game.players.find((player) => !player.ai)!
  const ais = game.players.filter((player) => player.ai)

  return (
    <li className="card playing">
      <div className="game-name">
        <CpuIcon />
        <strong>vs AI</strong>
      </div>
      <dl>
        <dt>Player</dt>
        <PlayerName player={user} />
        <dt>{ais.length > 1 ? 'AIs' : 'AI'}</dt>
        {ais.map((ai) => (
          <PlayerName key={ai.name} player={ai} />
        ))}
        <dt>Board</dt>
        <dd>{`${game.boardWidth} x ${game.boardHeight}`}</dd>
        <dt>Timer</dt>
        <dd>{TIMER_LABELS[game.timer]}</dd>
      </dl>
      <p className="in-progress">
        In progress
        <LockIcon />
      </p>
    </li>
  )
}
