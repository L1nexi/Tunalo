from core.models.scheduling import DecisionMode, FactualPlaylistState, FactualPlaylistStatus, ModeEvaluation


def deduce_mode(factual: FactualPlaylistState, paused: bool, manual_requested: bool) -> ModeEvaluation:
    if manual_requested:
        mode = DecisionMode.MANUAL
    elif paused:
        mode = DecisionMode.PAUSE
    elif factual.status == FactualPlaylistStatus.NO_PLAYLIST:
        mode = DecisionMode.RECOVERY
    else:
        mode = DecisionMode.NORMAL
    return ModeEvaluation(mode=mode, factual_playlist=factual)
