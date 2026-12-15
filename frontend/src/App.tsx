import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createGameSocket } from './game/gameSocket'
import type { GameSocket, GameSocketFactory } from './game/gameSocket'
import { gameSocketUrl } from './game/socketUrl'
import type {
  CreateAIGameRequest,
  CreateGameRequest,
  GameOver,
  GameState,
  GameSummary,
  InactivityAlert as InactivityAlertMessage,
  JoinGameRequest,
  LobbyState,
  Player,
  Role,
  ServerError,
  VoteFailed,
  WaitAlert as WaitAlertMessage,
} from './game/types'
import { MIN_PLAYERS } from './game/validation'
import { waitingGameFlag } from './game/waitingGameFlag'
import { CreateGameForm } from './screens/CreateGameForm'
import { GameScreen } from './screens/GameScreen'
import { HowToPlay } from './howToPlay/HowToPlay'
import { HomeScreen } from './screens/HomeScreen'
import { IdleAlert } from './screens/IdleAlert'
import { InactivityAlert } from './screens/InactivityAlert'
import { JoinGameForm } from './screens/JoinGameForm'
import { PlayVsAIForm } from './screens/PlayVsAIForm'
import { WaitAlert } from './screens/WaitAlert'
import { WaitingScreen } from './screens/WaitingScreen'
import { useIdleDisconnect } from './screens/useIdleDisconnect'
import { WinnerScreen } from './screens/WinnerScreen'

type View =
  | { screen: 'home'; notice?: string }
  // `submitting` is set from a sent create_game until the server answers it.
  | { screen: 'form'; serverError?: ServerError; submitting?: boolean }
  // `submitting` is set from a sent create_ai_game until the server answers it.
  | { screen: 'ai-form'; serverError?: ServerError; submitting?: boolean }
  // Only the name is kept: the game itself is always read from the live lobby.
  | { screen: 'join'; gameName: string; serverError?: ServerError }
  // `me` is the user's own name in the game.
  | {
      screen: 'waiting'
      game: GameSummary
      role: Role
      me: string
      /** The host's open wait alert, until it is answered. */
      waitAlert?: WaitAlertMessage
      /** Set by the first wait alert: the host may then start the game early. */
      startAvailable?: boolean
      /** Set from a sent start_game until the server answers it. */
      startPending?: boolean
    }
  // The states name players only, so their colors come from the waiting room.
  | {
      screen: 'playing'
      state: GameState
      players: Player[]
      me: string
      /** The last failed vote, until the next move. */
      failedVote?: VoteFailed
      /** Who last lost a turn to the clock, until the next move. */
      timedOut?: string
      /** Who was last removed for inactivity, until the next move. */
      removed?: string
      /** The server's open inactivity alert, until it is answered. */
      inactivityAlert?: InactivityAlertMessage
    }
  | { screen: 'finished'; gameOver: GameOver; players: Player[]; me: string }
  // The guide to the rules. It keeps its own pages and never uses the socket.
  | { screen: 'how-to-play' }

// The screens where the user is not seated in a game, so an idle connection
// can be dropped without costing anyone their seat.
const IDLE_SCREENS: ReadonlySet<View['screen']> = new Set([
  'home',
  'form',
  'ai-form',
  'join',
  'finished',
  'how-to-play',
])

const CONNECTING: LobbyState = { status: 'connecting', games: [] }
const DISCONNECTED: LobbyState = { status: 'disconnected', games: [] }
const DISCONNECTED_IDLE: LobbyState = { ...DISCONNECTED, reason: 'idle' }
// Why the server closed the connection on purpose, as the lobby tells it.
type ServerCloseReason = 'removed' | 'wait_expired'

const CONNECTION_LOST_NOTICES: Record<Role, string> = {
  host: 'Connection lost, the game was removed',
  player: 'Connection lost, you left the game',
}
const GAME_FULL_NOTICE = 'That game is full'
const GAME_STARTED_NOTICE = 'That game has already started'
const GAME_GONE_NOTICE = 'That game is no longer available'
const GAME_CLOSED_NOTICE = 'The host closed the game'

interface AppProps {
  createSocket?: GameSocketFactory
}

// The join form cannot outlive a game that is gone or has started.
function viewAfterLobbyUpdate(view: View, games: GameSummary[]): View {
  if (view.screen !== 'join') return view
  const game = games.find(({ name }) => name === view.gameName)
  if (!game) return { screen: 'home', notice: GAME_GONE_NOTICE }
  return game.status === 'playing'
    ? { screen: 'home', notice: GAME_STARTED_NOTICE }
    : view
}

// The notice of a failed vote lasts until the next move or proposal. The state
// sent along with the failure brings neither. The notice of a timeout lasts until
// the next mark: the state sent along with it already passes the turn. So does
// the notice of a removal.
function viewAfterGameState(view: View, state: GameState): View {
  if (view.screen !== 'playing') return view
  const marked =
    state.lastMove?.row !== view.state.lastMove?.row ||
    state.lastMove?.col !== view.state.lastMove?.col
  const moved = marked || state.currentPlayer !== view.state.currentPlayer
  const failedVote = moved || state.vote ? undefined : view.failedVote
  const timedOut = marked ? undefined : view.timedOut
  const removed = marked ? undefined : view.removed
  return { ...view, state, failedVote, timedOut, removed }
}

// An error answers a form. One that arrives after the user left it is dropped.
function viewAfterServerError(view: View, serverError: ServerError): View {
  switch (view.screen) {
    case 'form':
    case 'ai-form':
      // The answer ends the submit, so the form is usable again.
      return { screen: view.screen, serverError }
    case 'join':
      if (serverError.code === 'game_in_progress') {
        return { screen: 'home', notice: GAME_STARTED_NOTICE }
      }
      if (serverError.code === 'game_full') {
        return { screen: 'home', notice: GAME_FULL_NOTICE }
      }
      if (serverError.code === 'game_not_found') {
        return { screen: 'home', notice: GAME_GONE_NOTICE }
      }
      return { ...view, serverError }
    case 'waiting':
      // A rejected start leaves the game waiting, so it can be tried again.
      return serverError.code === 'not_enough_players' ||
        serverError.code === 'start_unavailable'
        ? { ...view, startPending: false }
        : view
    case 'home':
    case 'playing':
    case 'finished':
    case 'how-to-play':
      return view
  }
}

function withoutWaitAlert(view: View): View {
  return view.screen === 'waiting' && view.waitAlert
    ? { ...view, waitAlert: undefined }
    : view
}

function withoutInactivityAlert(view: View): View {
  return view.screen === 'playing' && view.inactivityAlert
    ? { ...view, inactivityAlert: undefined }
    : view
}

function viewAfterConnectionLoss(view: View): View {
  switch (view.screen) {
    case 'waiting':
      return { screen: 'home', notice: CONNECTION_LOST_NOTICES[view.role] }
    case 'playing':
      // Whoever created the game is just another player once it starts.
      return { screen: 'home', notice: CONNECTION_LOST_NOTICES.player }
    case 'form':
    case 'ai-form':
    case 'join':
      return { screen: 'home' }
    case 'home':
    // The game is over, so there is nothing left to lose.
    case 'finished':
    // The guide needs no connection.
    case 'how-to-play':
      return view
  }
}

// The connection state changes, but the "Play vs AI" button stays as the last
// games_list left it: only disabled while there is no connection.
function keepingAI(next: LobbyState) {
  return (current: LobbyState): LobbyState => ({
    ...next,
    aiAvailable: current.aiAvailable,
  })
}

// A game still flagged at load time was lost when the page was refreshed.
function initialView(): View {
  const role = waitingGameFlag.get()
  return role
    ? { screen: 'home', notice: CONNECTION_LOST_NOTICES[role] }
    : { screen: 'home' }
}

function App({ createSocket = createGameSocket }: AppProps) {
  const [view, setView] = useState(initialView)
  const [lobby, setLobby] = useState(CONNECTING)
  const socketRef = useRef<GameSocket | null>(null)
  // Set from the moment the user cancels their game until they enter another.
  const cancelledRef = useRef(false)
  // Set when the server says why it is about to close the socket.
  const serverCloseRef = useRef<ServerCloseReason | null>(null)

  // Cleared here, not in initialView, which StrictMode runs twice.
  useEffect(() => waitingGameFlag.clear(), [])

  // A refresh during play loses the game too, as a player even for its creator.
  useEffect(() => {
    if (view.screen === 'playing') waitingGameFlag.set('player')
  }, [view.screen])

  // StrictMode opens, closes and reopens the socket. That is safe, because
  // subscribing changes nothing on the server; create_game and join_game are only
  // sent on submit.
  const connectOnLoad = useEffectEvent(() => connect())
  useEffect(() => {
    connectOnLoad()
    return () => socketRef.current?.close()
  }, [])

  // Only a live connection can go idle: none while connecting, and losing it
  // cancels the period and closes the alert.
  const idle = useIdleDisconnect({
    enabled: lobby.status === 'ready' && IDLE_SCREENS.has(view.screen),
    onExpire: disconnectIdle,
  })

  function enterWaitingRoom(game: GameSummary, role: Role) {
    cancelledRef.current = false
    waitingGameFlag.set(role)
    // The host is the first player. Whoever has just joined is the last one.
    const self = role === 'host' ? game.players[0] : game.players.at(-1)!
    setView({ screen: 'waiting', game, role, me: self.name })
  }

  function openSocket(): GameSocket {
    const socket = createSocket(
      gameSocketUrl(import.meta.env.VITE_WS_URL, window.location),
    )
    socket.on('games_list', ({ games, aiAvailable }) => {
      setLobby({ status: 'ready', games, aiAvailable })
      setView((current) => viewAfterLobbyUpdate(current, games))
    })
    socket.on('game_created', (game) => {
      enterWaitingRoom(game, 'host')
    })
    socket.on('game_joined', (game) => enterWaitingRoom(game, 'player'))
    socket.on('game_updated', (game) =>
      setView((current) =>
        current.screen === 'waiting' ? { ...current, game } : current,
      ),
    )
    socket.on('game_started', ({ state, game }) => {
      // The server can start a game before it reads the cancel_game, which it
      // then ignores. Without leaving, the host would stay seated unseen.
      if (cancelledRef.current) {
        cancelledRef.current = false
        socket.leave()
      }
      setView((current) => {
        if (current.screen === 'waiting') {
          return {
            screen: 'playing',
            state,
            players: current.game.players,
            me: current.me,
          }
        }
        // A game against the AI starts straight from its form, with its players.
        if (current.screen === 'ai-form' && game) {
          const user = game.players.find((player) => !player.ai)!
          return { screen: 'playing', state, players: game.players, me: user.name }
        }
        return current
      })
    })
    socket.on('game_state', (state) =>
      setView((current) => viewAfterGameState(current, state)),
    )
    socket.on('vote_failed', (failedVote) =>
      setView((current) =>
        current.screen === 'playing' ? { ...current, failedVote } : current,
      ),
    )
    socket.on('turn_timed_out', ({ player }) =>
      setView((current) =>
        current.screen === 'playing'
          ? { ...current, timedOut: player }
          : current,
      ),
    )
    socket.on('inactivity_alert', (inactivityAlert) =>
      setView((current) =>
        current.screen === 'playing' ? { ...current, inactivityAlert } : current,
      ),
    )
    socket.on('inactivity_cleared', () => setView(withoutInactivityAlert))
    socket.on('player_removed', ({ player }) =>
      setView((current) =>
        current.screen === 'playing' ? { ...current, removed: player } : current,
      ),
    )
    socket.on('removed_for_inactivity', () => {
      serverCloseRef.current = 'removed'
    })
    socket.on('wait_alert', (waitAlert) =>
      setView((current) =>
        current.screen === 'waiting'
          ? { ...current, waitAlert, startAvailable: true }
          : current,
      ),
    )
    socket.on('wait_cleared', () => setView(withoutWaitAlert))
    socket.on('wait_expired', () => {
      // The game is gone on purpose, so no lost-game notice after a refresh.
      waitingGameFlag.clear()
      serverCloseRef.current = 'wait_expired'
    })
    socket.on('game_over', (gameOver) => {
      waitingGameFlag.clear()
      setView((current) =>
        current.screen === 'playing'
          ? {
              screen: 'finished',
              gameOver,
              players: current.players,
              me: current.me,
            }
          : current,
      )
    })
    socket.on('game_closed', () => {
      waitingGameFlag.clear()
      setView({ screen: 'home', notice: GAME_CLOSED_NOTICE })
    })
    socket.on('error', (serverError) =>
      setView((current) => viewAfterServerError(current, serverError)),
    )
    socket.on('close', ({ intentional }) => {
      if (intentional) return
      waitingGameFlag.clear()
      socketRef.current = null
      if (serverCloseRef.current) {
        // Not a lost connection: the server closed it on purpose.
        setLobby(keepingAI({ ...DISCONNECTED, reason: serverCloseRef.current }))
        setView({ screen: 'home' })
        return
      }
      setLobby(keepingAI(DISCONNECTED))
      setView(viewAfterConnectionLoss)
    })
    return socket
  }

  function connect() {
    serverCloseRef.current = null
    socketRef.current = openSocket()
    socketRef.current.subscribeLobby()
  }

  // Closed on purpose, so the socket's close handler leaves this to us.
  function disconnectIdle() {
    socketRef.current?.close()
    socketRef.current = null
    waitingGameFlag.clear()
    setLobby(keepingAI(DISCONNECTED_IDLE))
    // The guide needs no connection, so the user stays in it.
    setView((current) =>
      current.screen === 'how-to-play' ? current : { screen: 'home' },
    )
  }

  // Only ever called by the user: there is no automatic reconnection.
  function retry() {
    setLobby(keepingAI(CONNECTING))
    connect()
  }

  function createGame(request: CreateGameRequest) {
    // "Create game" is only enabled while there is a connected socket.
    socketRef.current?.createGame(request)
    setView((current) =>
      current.screen === 'form' ? { ...current, submitting: true } : current,
    )
  }

  function createAIGame(request: CreateAIGameRequest) {
    // "Play vs AI" is only enabled while there is a connected socket.
    socketRef.current?.createAIGame(request)
    setView((current) =>
      current.screen === 'ai-form' ? { ...current, submitting: true } : current,
    )
  }

  function joinGame(request: JoinGameRequest) {
    socketRef.current?.joinGame(request)
  }

  // The lobby is shown right away, without waiting for the server's reply.
  // While waiting, a host cancels the game; everyone else just leaves it.
  function leaveGame(role: Role) {
    waitingGameFlag.clear()
    if (role === 'host') {
      cancelledRef.current = true
      socketRef.current?.cancel()
    } else socketRef.current?.leave()
    setView({ screen: 'home' })
  }

  // Leaving a form or a finished game sends nothing: the lobby is already live.
  function goHome() {
    setView({ screen: 'home' })
  }

  function answerInactivityAlert() {
    socketRef.current?.stillHere()
    setView(withoutInactivityAlert)
  }

  function keepWaiting() {
    socketRef.current?.keepWaiting()
    setView(withoutWaitAlert)
  }

  function startGame() {
    if (view.screen !== 'waiting' || view.startPending) return
    socketRef.current?.startGame()
    setView((current) =>
      current.screen === 'waiting' ? { ...current, startPending: true } : current,
    )
  }

  const inactivityAlert =
    view.screen === 'playing' ? view.inactivityAlert : undefined

  return (
    <>
      {/* Always rendered, so the screen is not remounted when the alert opens. */}
      <div
        className="screen-frame"
        inert={
          idle.alertOpen ||
          inactivityAlert !== undefined ||
          (view.screen === 'waiting' && view.waitAlert !== undefined)
        }
      >
        {renderScreen()}
      </div>
      {idle.alertOpen && (
        <IdleAlert secondsLeft={idle.secondsLeft} onStay={idle.stayConnected} />
      )}
      {inactivityAlert && (
        <InactivityAlert
          alert={inactivityAlert}
          onAnswer={answerInactivityAlert}
        />
      )}
      {view.screen === 'waiting' && view.waitAlert && (
        <WaitAlert
          alert={view.waitAlert}
          canStart={view.game.players.length >= MIN_PLAYERS}
          pending={view.startPending ?? false}
          onKeepWaiting={keepWaiting}
          onStartNow={startGame}
          onCancel={() => leaveGame(view.role)}
        />
      )}
    </>
  )

  function renderScreen() {
    switch (view.screen) {
      case 'home':
        return (
          <HomeScreen
            lobby={lobby}
            notice={view.notice}
            onRetry={retry}
            onCreateGame={() => setView({ screen: 'form' })}
            onPlayVsAI={() => setView({ screen: 'ai-form' })}
            onJoin={(gameName) => setView({ screen: 'join', gameName })}
            onHowToPlay={() => setView({ screen: 'how-to-play' })}
          />
        )
      case 'form':
        return (
          <CreateGameForm
            onSubmit={createGame}
            onCancel={goHome}
            serverError={view.serverError}
            submitting={view.submitting}
          />
        )
      case 'ai-form':
        return (
          <PlayVsAIForm
            onSubmit={createAIGame}
            onCancel={goHome}
            serverError={view.serverError}
            submitting={view.submitting}
          />
        )
      case 'join': {
        const game = lobby.games.find(({ name }) => name === view.gameName)
        return (
          game && (
            <JoinGameForm
              game={game}
              onSubmit={joinGame}
              onBack={goHome}
              serverError={view.serverError}
            />
          )
        )
      }
      case 'waiting':
        return (
          <WaitingScreen
            game={view.game}
            role={view.role}
            onLeave={() => leaveGame(view.role)}
            startAvailable={view.startAvailable}
            startPending={view.startPending}
            onStart={startGame}
          />
        )
      case 'playing':
        return (
          <GameScreen
            state={view.state}
            players={view.players}
            me={view.me}
            failedVote={view.failedVote}
            timedOut={view.timedOut}
            removed={view.removed}
            onMark={(row, col) => {
              // Inert already blocks the board; this keeps any mark out too.
              if (!view.inactivityAlert) socketRef.current?.markCell(row, col)
            }}
            onChoose={(index) => socketRef.current?.chooseU(index)}
            onPropose={() => socketRef.current?.proposeEnd()}
            onVote={(end) => socketRef.current?.voteEnd(end)}
            onReady={() => socketRef.current?.ready()}
            onLeave={() => leaveGame('player')}
          />
        )
      case 'finished':
        return (
          <WinnerScreen
            gameOver={view.gameOver}
            players={view.players}
            me={view.me}
            onClose={goHome}
          />
        )
      case 'how-to-play':
        return <HowToPlay onExit={goHome} />
    }
  }
}

export default App
