from app.games.match import Match


def begin_play(match: Match) -> Match:
    """Skip the preparation of a new match, so its first turn starts now."""
    for player in match.remaining_players():
        match.ready(player)
    return match
