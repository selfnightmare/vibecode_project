import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from api.poker_engine import Card, HandCategory, evaluate_hand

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
    strength = _estimate_strength(hole_cards, community_cards)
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


def _estimate_strength(
    hole_cards: Sequence[Card], community_cards: Sequence[Card]
) -> float:
    cards = [*hole_cards, *community_cards]
    if len(cards) >= 5:
        rank = evaluate_hand(cards)
        category_strength = {
            HandCategory.HIGH_CARD: 0.1,
            HandCategory.ONE_PAIR: 0.28,
            HandCategory.TWO_PAIR: 0.45,
            HandCategory.THREE_OF_A_KIND: 0.6,
            HandCategory.STRAIGHT: 0.7,
            HandCategory.FLUSH: 0.8,
            HandCategory.FULL_HOUSE: 0.88,
            HandCategory.FOUR_OF_A_KIND: 0.95,
            HandCategory.STRAIGHT_FLUSH: 0.98,
            HandCategory.ROYAL_FLUSH: 1.0,
        }
        kicker_bonus = rank.tiebreakers[0] / 200 if rank.tiebreakers else 0
        return min(1.0, category_strength[rank.category] + kicker_bonus)

    first, second = sorted((card.rank for card in hole_cards), reverse=True)
    if first == second:
        return 0.28 + first / 100
    high_card_bonus = max(0, first - 10) * 0.015
    suited_bonus = 0.035 if hole_cards[0].suit == hole_cards[1].suit else 0
    connected_bonus = 0.025 if first - second <= 2 else 0
    return min(0.35, 0.08 + high_card_bonus + suited_bonus + connected_bonus)


def _raise_size(available_stack: int, pot: int) -> int:
    if available_stack <= 0:
        return 0
    return min(available_stack, max(1, round(max(pot, 1) * 0.5)))
