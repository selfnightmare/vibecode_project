import pytest

from api.poker_engine import (
    Card,
    HandCategory,
    allocate_two_player_pot,
    create_deck,
    deal_community_cards,
    deal_new_hand,
    evaluate_hand,
    shuffle_deck,
)


def cards(*rank_suits: tuple[int, str]) -> list[Card]:
    return [Card(rank, suit) for rank, suit in rank_suits]


def test_hand_categories_are_ranked_from_high_card_to_royal_flush() -> None:
    hands = [
        cards(
            (2, "clubs"), (5, "diamonds"), (8, "hearts"), (11, "spades"), (14, "clubs")
        ),
        cards(
            (2, "clubs"), (2, "diamonds"), (8, "hearts"), (11, "spades"), (14, "clubs")
        ),
        cards(
            (2, "clubs"), (2, "diamonds"), (8, "hearts"), (8, "spades"), (14, "clubs")
        ),
        cards(
            (2, "clubs"), (2, "diamonds"), (2, "hearts"), (11, "spades"), (14, "clubs")
        ),
        cards(
            (2, "clubs"), (3, "diamonds"), (4, "hearts"), (5, "spades"), (6, "clubs")
        ),
        cards(
            (2, "hearts"), (5, "hearts"), (8, "hearts"), (11, "hearts"), (14, "hearts")
        ),
        cards(
            (2, "clubs"), (2, "diamonds"), (2, "hearts"), (8, "spades"), (8, "clubs")
        ),
        cards(
            (2, "clubs"), (2, "diamonds"), (2, "hearts"), (2, "spades"), (14, "clubs")
        ),
        cards(
            (2, "spades"), (3, "spades"), (4, "spades"), (5, "spades"), (6, "spades")
        ),
        cards(
            (10, "spades"),
            (11, "spades"),
            (12, "spades"),
            (13, "spades"),
            (14, "spades"),
        ),
    ]

    ranks = [evaluate_hand(hand) for hand in hands]

    assert [rank.category for rank in ranks] == list(HandCategory)
    assert ranks == sorted(ranks)


def test_wheel_straight_is_five_high_and_beats_six_high_wheel() -> None:
    wheel = cards(
        (14, "clubs"), (2, "diamonds"), (3, "hearts"), (4, "spades"), (5, "clubs")
    )
    six_high = cards(
        (2, "clubs"), (3, "diamonds"), (4, "hearts"), (5, "spades"), (6, "clubs")
    )

    assert evaluate_hand(wheel).category == HandCategory.STRAIGHT
    assert evaluate_hand(wheel).tiebreakers == (5,)
    assert evaluate_hand(six_high) > evaluate_hand(wheel)


def test_best_five_of_seven_cards_is_used() -> None:
    seven_cards = cards(
        (14, "clubs"),
        (14, "diamonds"),
        (14, "hearts"),
        (14, "spades"),
        (13, "clubs"),
        (13, "diamonds"),
        (2, "hearts"),
    )

    rank = evaluate_hand(seven_cards)

    assert rank.category == HandCategory.FOUR_OF_A_KIND
    assert rank.tiebreakers == (14, 13)


def test_equal_categories_use_kickers_to_break_ties() -> None:
    ace_pair = cards(
        (14, "clubs"), (14, "diamonds"), (13, "hearts"), (9, "spades"), (4, "clubs")
    )
    king_pair = cards(
        (13, "clubs"), (13, "diamonds"), (14, "hearts"), (9, "spades"), (4, "clubs")
    )

    assert evaluate_hand(ace_pair) > evaluate_hand(king_pair)


def test_seeded_shuffle_and_deal_are_reproducible_without_mutating_deck() -> None:
    deck = create_deck()
    original = list(deck)

    assert shuffle_deck(deck, seed=17) == shuffle_deck(deck, seed=17)
    assert deck == original
    assert len(set(shuffle_deck(deck, seed=17))) == 52
    player, bot, remaining = deal_new_hand(seed=17)
    assert len(player) == len(bot) == 2
    assert len(remaining) == 48
    assert not set(player + bot).intersection(remaining)


def test_community_cards_are_dealt_by_street() -> None:
    deck = create_deck()
    flop, deck = deal_community_cards(deck, "flop")
    turn, deck = deal_community_cards(deck, "turn")
    river, deck = deal_community_cards(deck, "river")

    assert (len(flop), len(turn), len(river), len(deck)) == (3, 1, 1, 47)
    assert len(set(flop + turn + river)) == 5


def test_two_player_pot_returns_uncalled_side_amount_to_larger_stack() -> None:
    assert allocate_two_player_pot(100, 60, "player") == (160, 0)
    assert allocate_two_player_pot(100, 60, "bot") == (40, 120)
    assert allocate_two_player_pot(100, 60, "tie") == (100, 60)
    assert allocate_two_player_pot(60, 100, "player") == (120, 40)
    assert allocate_two_player_pot(60, 100, "bot") == (0, 160)


@pytest.mark.parametrize(
    ("hand", "message"),
    [
        (
            cards((2, "clubs"), (3, "clubs"), (4, "clubs"), (5, "clubs")),
            "between 5 and 7",
        ),
        (
            cards(
                (2, "clubs"), (2, "clubs"), (4, "hearts"), (5, "spades"), (6, "clubs")
            ),
            "duplicate",
        ),
    ],
)
def test_invalid_hands_are_rejected(hand: list[Card], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        evaluate_hand(hand)


def test_invalid_community_stage_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown community-card stage"):
        deal_community_cards(create_deck(), "pre-flop")


@pytest.mark.parametrize("rank", [True, 2.0])
def test_card_rank_must_be_an_integer(rank: float | bool) -> None:
    with pytest.raises(ValueError, match="rank must be an integer"):
        Card(rank=rank, suit="clubs")
