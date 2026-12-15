import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from api.poker_engine import Card, create_deck, evaluate_hand

BotAction = Literal["fold", "check", "call", "raise"]


@dataclass(frozen=True)
class BotProfile:
    name: str
    description: str
    aggression: float
    risk_tolerance: float


@dataclass(frozen=True)
class BotDecision:
    action: BotAction
    amount: int = 0


def choose_action(
    hole_cards: Sequence[Card],
    community_cards: Sequence[Card],
    profile: BotProfile,
    to_call: int,
    stack: int,
    pot: int,
    rng: random.Random | None = None,
) -> BotDecision:
    """Choose a legal fold/check/call/raise decision from hand and profile."""
    if to_call < 0 or stack < 0 or pot < 0:
        raise ValueError("Call amount, stack, and pot cannot be negative.")
    if len(hole_cards) != 2:
        raise ValueError("The bot must have exactly two hole cards.")
    if not 0 <= profile.aggression <= 1 or not 0 <= profile.risk_tolerance <= 1:
        raise ValueError("Bot profile values must be between 0 and 1.")
    if stack == 0:
        return BotDecision("check" if to_call == 0 else "call", 0)

    random_source = rng if rng is not None else random.Random()
    strength = estimate_equity(hole_cards, community_cards, rng=random_source)
    if to_call:
        call_cost = min(to_call, stack)
        pot_odds = call_cost / max(pot + call_cost, 1)
        fold_threshold = 0.18 + (1 - profile.risk_tolerance) * 0.3
        if (
            strength < max(fold_threshold, pot_odds)
            and random_source.random() > profile.risk_tolerance
        ):
            return BotDecision("fold")
        if strength >= 0.82 and profile.aggression >= 0.6 and stack > call_cost:
            return BotDecision("raise", _raise_size(stack - call_cost, pot))
        return BotDecision("call", call_cost)

    raise_threshold = 0.62 - profile.risk_tolerance * 0.12
    if strength >= raise_threshold and random_source.random() < profile.aggression:
        return BotDecision("raise", _raise_size(stack, pot))
    return BotDecision("check")


def estimate_equity(
    hole_cards: Sequence[Card],
    community_cards: Sequence[Card],
    rng: random.Random | None = None,
    simulations: int = 750,
) -> float:
    """Estimate win probability by simulating unseen opponent and board cards."""
    if len(hole_cards) != 2:
        raise ValueError("The bot must have exactly two hole cards.")
    if len(community_cards) > 5:
        raise ValueError("A hand cannot contain more than five community cards.")
    if isinstance(simulations, bool) or not isinstance(simulations, int) or simulations <= 0:
        raise ValueError("Simulation count must be a positive integer.")

    known_cards = [*hole_cards, *community_cards]
    if len(set(known_cards)) != len(known_cards):
        raise ValueError("Hole and community cards cannot contain duplicates.")
    available_cards = [card for card in create_deck() if card not in known_cards]
    missing_community = 5 - len(community_cards)
    random_source = rng if rng is not None else random.Random()
    wins = 0.0

    for _ in range(simulations):
        dealt = random_source.sample(available_cards, 2 + missing_community)
        opponent_hole = dealt[:2]
        board = [*community_cards, *dealt[2:]]
        player_rank = evaluate_hand([*hole_cards, *board])
        bot_rank = evaluate_hand([*opponent_hole, *board])
        if player_rank > bot_rank:
            wins += 1
        elif player_rank == bot_rank:
            wins += 0.5

    return wins / simulations


def _raise_size(available_stack: int, pot: int) -> int:
    if available_stack <= 0:
        return 0
    return min(available_stack, max(1, round(max(pot, 1) * 0.5)))
