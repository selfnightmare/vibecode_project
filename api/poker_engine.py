import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum
from itertools import combinations
from typing import Literal

RANKS = tuple(range(2, 15))
SUITS = ("clubs", "diamonds", "hearts", "spades")
HAND_SIZE = 5
MIN_EVALUATION_CARDS = 5
MAX_EVALUATION_CARDS = 7


class HandCategory(IntEnum):
    HIGH_CARD = 0
    ONE_PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8
    ROYAL_FLUSH = 9


@dataclass(frozen=True)
class Card:
    """A standard playing card; ace is represented by rank 14."""

    rank: int
    suit: str

    def __post_init__(self) -> None:
        if (
            isinstance(self.rank, bool)
            or not isinstance(self.rank, int)
            or self.rank not in RANKS
        ):
            raise ValueError(
                f"Card rank must be an integer from 2 to 14: {self.rank!r}"
            )
        if self.suit not in SUITS:
            raise ValueError(f"Unknown card suit: {self.suit!r}")


@dataclass(frozen=True, order=True)
class HandRank:
    """Comparable hand strength; larger categories and kickers win."""

    category: HandCategory
    tiebreakers: tuple[int, ...]

    @property
    def name(self) -> str:
        return self.category.name.lower()


def create_deck() -> list[Card]:
    """Return a fresh standard 52-card deck."""
    return [Card(rank, suit) for suit in SUITS for rank in RANKS]


def shuffle_deck(deck: Sequence[Card], seed: int | None = None) -> list[Card]:
    """Return a shuffled copy of a deck, optionally using a reproducible seed."""
    _validate_unique_cards(deck)
    shuffled = list(deck)
    random.Random(seed).shuffle(shuffled)
    return shuffled


def deal_cards(deck: Sequence[Card], count: int) -> tuple[list[Card], list[Card]]:
    """Deal ``count`` cards from the top, returning dealt and remaining cards."""
    _validate_unique_cards(deck)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("Card count must be a non-negative integer.")
    if count > len(deck):
        raise ValueError(f"Cannot deal {count} cards from a deck of {len(deck)}.")
    return list(deck[:count]), list(deck[count:])


def deal_new_hand(
    seed: int | None = None,
) -> tuple[list[Card], list[Card], list[Card]]:
    """Deal two hole cards each to player and bot, plus the undealt deck."""
    deck = shuffle_deck(create_deck(), seed)
    player_cards: list[Card] = []
    bot_cards: list[Card] = []
    for _ in range(2):
        dealt, deck = deal_cards(deck, 1)
        player_cards.extend(dealt)
        dealt, deck = deal_cards(deck, 1)
        bot_cards.extend(dealt)
    return player_cards, bot_cards, deck


def deal_community_cards(
    deck: Sequence[Card], stage: str
) -> tuple[list[Card], list[Card]]:
    """Deal the community cards for a flop, turn, or river."""
    cards_per_stage = {"flop": 3, "turn": 1, "river": 1}
    try:
        count = cards_per_stage[stage]
    except KeyError as error:
        raise ValueError(f"Unknown community-card stage: {stage!r}") from error
    return deal_cards(deck, count)


def allocate_two_player_pot(
    player_contribution: int,
    bot_contribution: int,
    winner: Literal["player", "bot", "tie"],
) -> tuple[int, int]:
    """Allocate a heads-up pot, including the uncalled side portion."""
    if player_contribution < 0 or bot_contribution < 0:
        raise ValueError("Player and bot contributions cannot be negative.")
    if player_contribution == 0 and bot_contribution == 0:
        return 0, 0

    main_pot = 2 * min(player_contribution, bot_contribution)
    side_pot = abs(player_contribution - bot_contribution)
    if winner == "player":
        return (
            main_pot + (side_pot if player_contribution > bot_contribution else 0),
            side_pot if bot_contribution > player_contribution else 0,
        )
    if winner == "bot":
        return (
            side_pot if player_contribution > bot_contribution else 0,
            main_pot + (side_pot if bot_contribution > player_contribution else 0),
        )
    if player_contribution > bot_contribution:
        return side_pot + main_pot // 2, main_pot // 2
    if bot_contribution > player_contribution:
        return main_pot // 2, side_pot + main_pot // 2
    return main_pot // 2, main_pot - main_pot // 2


def evaluate_hand(cards: Sequence[Card]) -> HandRank:
    """Return the rank of the best five-card hand from five to seven cards."""
    if not MIN_EVALUATION_CARDS <= len(cards) <= MAX_EVALUATION_CARDS:
        raise ValueError("A hand must contain between 5 and 7 cards.")
    _validate_unique_cards(cards)
    return max(
        _evaluate_five_card_hand(hand) for hand in combinations(cards, HAND_SIZE)
    )


def _evaluate_five_card_hand(cards: Sequence[Card]) -> HandRank:
    ranks = [card.rank for card in cards]
    counts = Counter(ranks)
    groups = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)
    is_flush = len({card.suit for card in cards}) == 1
    straight_high = _straight_high_card(set(ranks))

    if is_flush and straight_high == 14 and set(ranks) == {10, 11, 12, 13, 14}:
        return HandRank(HandCategory.ROYAL_FLUSH, (14,))
    if is_flush and straight_high:
        return HandRank(HandCategory.STRAIGHT_FLUSH, (straight_high,))
    if groups[0][1] == 4:
        quad_rank = groups[0][0]
        kicker = max(rank for rank in ranks if rank != quad_rank)
        return HandRank(HandCategory.FOUR_OF_A_KIND, (quad_rank, kicker))
    if groups[0][1] == 3 and groups[1][1] == 2:
        return HandRank(HandCategory.FULL_HOUSE, (groups[0][0], groups[1][0]))
    if is_flush:
        return HandRank(HandCategory.FLUSH, tuple(sorted(ranks, reverse=True)))
    if straight_high:
        return HandRank(HandCategory.STRAIGHT, (straight_high,))
    if groups[0][1] == 3:
        trip_rank = groups[0][0]
        kickers = sorted((rank for rank in ranks if rank != trip_rank), reverse=True)
        return HandRank(HandCategory.THREE_OF_A_KIND, (trip_rank, *kickers))
    pairs = sorted((rank for rank, count in counts.items() if count == 2), reverse=True)
    if len(pairs) == 2:
        kicker = next(rank for rank, count in counts.items() if count == 1)
        return HandRank(HandCategory.TWO_PAIR, (*pairs, kicker))
    if len(pairs) == 1:
        pair_rank = pairs[0]
        kickers = sorted((rank for rank in ranks if rank != pair_rank), reverse=True)
        return HandRank(HandCategory.ONE_PAIR, (pair_rank, *kickers))
    return HandRank(HandCategory.HIGH_CARD, tuple(sorted(ranks, reverse=True)))


def _straight_high_card(ranks: set[int]) -> int | None:
    """Return the high card of a straight, treating ace as low for a wheel."""
    if 14 in ranks:
        ranks = ranks | {1}
    for high_card in range(14, 4, -1):
        if all(rank in ranks for rank in range(high_card - 4, high_card + 1)):
            return high_card
    return None


def _validate_unique_cards(cards: Sequence[Card]) -> None:
    if len(set(cards)) != len(cards):
        raise ValueError("A hand or deck cannot contain duplicate cards.")
