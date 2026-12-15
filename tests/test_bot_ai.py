import random

from api.bot_ai import BotProfile, choose_action, estimate_equity
from api.poker_engine import Card


def test_cautious_bot_can_fold_a_weak_hand_for_expensive_call() -> None:
    profile = BotProfile(
        name="Cautious",
        description="",
        aggression=0.25,
        risk_tolerance=0.2,
    )
    decision = choose_action(
        hole_cards=[Card(2, "clubs"), Card(7, "diamonds")],
        community_cards=[],
        profile=profile,
        to_call=80,
        stack=200,
        pot=50,
        rng=random.Random(0),
    )

    assert decision.action == "fold"


def test_aggressive_bot_can_raise_with_a_strong_made_hand() -> None:
    profile = BotProfile(
        name="Aggressive",
        description="",
        aggression=1,
        risk_tolerance=1,
    )
    decision = choose_action(
        hole_cards=[Card(9, "clubs"), Card(9, "diamonds")],
        community_cards=[
            Card(9, "hearts"),
            Card(2, "spades"),
            Card(3, "clubs"),
        ],
        profile=profile,
        to_call=0,
        stack=100,
        pot=20,
        rng=random.Random(0),
    )

    assert decision.action == "raise"
    assert 0 < decision.amount <= 100


def test_equity_orders_representative_hands_by_win_probability() -> None:
    premium = estimate_equity(
        [Card(14, "clubs"), Card(14, "diamonds")],
        [],
        rng=random.Random(17),
        simulations=2000,
    )
    weak = estimate_equity(
        [Card(2, "clubs"), Card(7, "diamonds")],
        [],
        rng=random.Random(17),
        simulations=2000,
    )
    made_trip = estimate_equity(
        [Card(9, "clubs"), Card(9, "diamonds")],
        [Card(9, "hearts"), Card(2, "spades"), Card(3, "clubs")],
        rng=random.Random(17),
        simulations=2000,
    )

    assert premium > 0.75
    assert weak < 0.4
    assert made_trip > 0.9
