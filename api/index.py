"""FastAPI endpoints for the stateless heads-up Texas Hold'em MVP."""

import json
import random
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt, field_validator

from api.bot_ai import BotDecision, BotProfile, choose_action
from api.poker_engine import (
    Card,
    allocate_two_player_pot,
    deal_community_cards,
    deal_new_hand,
    evaluate_hand,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILE_FILE = PROJECT_ROOT / "data" / "bot_profiles.json"
PUBLIC_DIRECTORY = PROJECT_ROOT / "public"
DEFAULT_STACK = 1000
SMALL_BLIND = 10
BIG_BLIND = 20
MAX_PLAYER_NAME_LENGTH = 40

app = FastAPI(title="PvE Poker API", version="1.0.0")


class CardModel(BaseModel):
    rank: StrictInt = Field(ge=2, le=14)
    suit: Literal["clubs", "diamonds", "hearts", "spades"]

    def to_card(self) -> Card:
        return Card(rank=self.rank, suit=self.suit)

    @classmethod
    def from_card(cls, card: Card) -> "CardModel":
        return cls(rank=card.rank, suit=card.suit)


class BotProfileModel(BaseModel):
    name: str
    description: str
    aggression: float = Field(ge=0, le=1)
    risk_tolerance: float = Field(ge=0, le=1)

    def to_profile(self) -> BotProfile:
        return BotProfile(**self.model_dump())


class NewHandRequest(BaseModel):
    player_name: str = Field(min_length=1, max_length=MAX_PLAYER_NAME_LENGTH)
    profile_id: str = "balanced"
    starting_stack: StrictInt = Field(default=DEFAULT_STACK, gt=0, le=1000000)
    seed: StrictInt | None = None

    @field_validator("player_name")
    @classmethod
    def player_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Player name cannot be blank.")
        return value


class GameState(BaseModel):
    player_name: str
    profile_id: str
    stage: Literal["pre-flop", "flop", "turn", "river"]
    player_hole: list[CardModel] = Field(min_length=2, max_length=2)
    bot_hole: list[CardModel] = Field(min_length=2, max_length=2)
    community_cards: list[CardModel] = Field(max_length=5)
    deck: list[CardModel] = Field(max_length=52)
    player_stack: StrictInt = Field(ge=0)
    bot_stack: StrictInt = Field(ge=0)
    pot: StrictInt = Field(ge=0)
    player_bet: StrictInt = Field(ge=0)
    bot_bet: StrictInt = Field(ge=0)
    player_acted: bool = False
    bot_acted: bool = False
    turn: Literal["player", "complete"] = "player"
    status: Literal["active", "complete"] = "active"
    winner: Literal["player", "bot", "tie"] | None = None
    bot_seed: int | None = None
    actions_taken: StrictInt = Field(default=0, ge=0)
    small_blind: StrictInt = Field(default=0, ge=0)
    big_blind: StrictInt = Field(default=0, ge=0)
    minimum_raise: StrictInt = Field(default=0, ge=0)
    player_contributions: StrictInt = Field(default=0, ge=0)
    bot_contributions: StrictInt = Field(default=0, ge=0)

    @field_validator("player_name")
    @classmethod
    def state_player_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > MAX_PLAYER_NAME_LENGTH:
            raise ValueError("Player name must contain 1 to 40 non-space characters.")
        return value

    @field_validator("community_cards")
    @classmethod
    def community_count_matches_stage(
        cls, cards: list[CardModel], info
    ) -> list[CardModel]:
        stage = info.data.get("stage")
        expected_count = {"pre-flop": 0, "flop": 3, "turn": 4, "river": 5}
        if stage in expected_count and len(cards) != expected_count[stage]:
            raise ValueError(
                f"{stage} requires {expected_count[stage]} community cards."
            )
        return cards

    @field_validator("deck")
    @classmethod
    def cards_are_unique(cls, deck: list[CardModel], info) -> list[CardModel]:
        all_cards = deck[:]
        for field in ("player_hole", "bot_hole", "community_cards"):
            all_cards.extend(info.data.get(field, []))
        card_ids = [(card.rank, card.suit) for card in all_cards]
        if len(card_ids) != len(set(card_ids)):
            raise ValueError("A game state cannot contain duplicate cards.")
        if len(card_ids) != 52:
            raise ValueError("A game state must account for all 52 cards.")
        return deck


class NewHandResponse(BaseModel):
    state: GameState
    bot_profile: BotProfileModel


class ActionRequest(BaseModel):
    state: GameState
    action: Literal["fold", "check", "call", "raise"]
    amount: StrictInt | None = Field(default=None, gt=0)


class ActionResponse(BaseModel):
    state: GameState
    player_action: str
    bot_action: str | None = None
    bot_amount: int = 0
    message: str


def _load_profiles() -> dict[str, BotProfileModel]:
    try:
        with PROFILE_FILE.open(encoding="utf-8") as profile_file:
            raw_profiles = json.load(profile_file)["profiles"]
        return {
            profile_id: BotProfileModel(**profile)
            for profile_id, profile in raw_profiles.items()
        }
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=500, detail="Bot profile configuration is invalid."
        ) from error


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/profiles")
def profiles() -> dict[str, dict[str, BotProfileModel]]:
    return {"profiles": _load_profiles()}


@app.post("/api/new-hand", response_model=NewHandResponse)
def new_hand(request: NewHandRequest) -> NewHandResponse:
    available_profiles = _load_profiles()
    if request.profile_id not in available_profiles:
        raise HTTPException(status_code=400, detail="Unknown bot profile.")

    player_cards, bot_cards, deck = deal_new_hand(seed=request.seed)
    small_blind = min(SMALL_BLIND, request.starting_stack)
    big_blind = min(BIG_BLIND, request.starting_stack)
    player_stack = request.starting_stack - small_blind
    bot_stack = request.starting_stack - big_blind
    state = GameState(
        player_name=request.player_name,
        profile_id=request.profile_id,
        player_hole=[CardModel.from_card(card) for card in player_cards],
        bot_hole=[CardModel.from_card(card) for card in bot_cards],
        community_cards=[],
        deck=[CardModel.from_card(card) for card in deck],
        stage="pre-flop",
        player_stack=player_stack,
        bot_stack=bot_stack,
        pot=0,
        player_bet=small_blind,
        bot_bet=big_blind,
        bot_acted=True,
        bot_seed=request.seed,
        small_blind=small_blind,
        big_blind=big_blind,
        minimum_raise=big_blind,
        player_contributions=small_blind,
        bot_contributions=big_blind,
    )
    return NewHandResponse(
        state=state, bot_profile=available_profiles[request.profile_id]
    )


@app.post("/api/action", response_model=ActionResponse)
def action(request: ActionRequest) -> ActionResponse:
    state = request.state.model_copy(deep=True)
    if state.status != "active" or state.turn != "player":
        raise HTTPException(status_code=400, detail="It is not the player's turn.")
    _ensure_contribution_tracking(state)

    to_call = max(state.player_bet, state.bot_bet) - state.player_bet
    if request.action == "check" and to_call:
        raise HTTPException(status_code=400, detail="Cannot check while facing a bet.")
    if request.action == "call" and not to_call:
        raise HTTPException(status_code=400, detail="There is no bet to call.")
    if request.action == "call" and state.player_stack == 0:
        raise HTTPException(status_code=400, detail="Call exceeds the player's stack.")
    if request.action == "raise" and request.amount is None:
        raise HTTPException(status_code=400, detail="A raise amount is required.")
    if request.action != "raise" and request.amount is not None:
        raise HTTPException(status_code=400, detail="Only a raise accepts an amount.")
    if request.action == "raise" and request.amount is not None:
        minimum_raise = max(state.minimum_raise, state.big_blind, 1)
        if request.amount < minimum_raise:
            raise HTTPException(
                status_code=400,
                detail=f"Raise must be at least {minimum_raise} chips.",
            )

    if request.action == "fold":
        state.player_acted = True
        _finish_hand(state, "bot")
        return ActionResponse(
            state=state,
            player_action="fold",
            message="Игрок сбросил карты. Победа бота.",
        )

    if request.action == "check":
        state.player_acted = True
    elif request.action == "call":
        payment = min(to_call, state.player_stack)
        state.player_stack -= payment
        state.player_bet += payment
        state.player_contributions += payment
        state.player_acted = True
    else:
        if request.amount is None:
            raise HTTPException(status_code=400, detail="A raise amount is required.")
        payment = to_call + request.amount
        if payment > state.player_stack:
            raise HTTPException(
                status_code=400, detail="Raise exceeds the player's stack."
            )
        state.player_stack -= payment
        state.player_bet += payment
        state.player_contributions += payment
        state.player_acted = True
        state.bot_acted = False
        state.minimum_raise = request.amount

    bot_action: str | None = None
    bot_amount = 0
    if not state.bot_acted:
        bot_action, bot_amount = _play_bot_turn(state)
        if bot_action == "fold":
            _finish_hand(state, "player")
            return ActionResponse(
                state=state,
                player_action=request.action,
                bot_action=bot_action,
                message="Бот сбросил карты. Победа игрока.",
            )
        if bot_action == "raise":
            state.turn = "player"
            state.bot_acted = True
            state.player_acted = False
            state.actions_taken += 1
            return ActionResponse(
                state=state,
                player_action=request.action,
                bot_action=bot_action,
                bot_amount=bot_amount,
                message="Бот повысил ставку.",
            )

    if state.player_acted and state.bot_acted:
        if state.player_stack == 0 or state.bot_stack == 0:
            _complete_all_in(state)
        elif state.player_bet == state.bot_bet:
            _advance_street(state)

    state.actions_taken += 1
    return ActionResponse(
        state=state,
        player_action=request.action,
        bot_action=bot_action,
        bot_amount=bot_amount,
        message="Ход выполнен.",
    )


def _play_bot_turn(state: GameState) -> tuple[str, int]:
    try:
        profile = _load_profiles()[state.profile_id].to_profile()
    except KeyError as error:
        raise HTTPException(status_code=400, detail="Unknown bot profile.") from error
    to_call = max(state.player_bet, state.bot_bet) - state.bot_bet
    decision = choose_action(
        hole_cards=[card.to_card() for card in state.bot_hole],
        community_cards=[card.to_card() for card in state.community_cards],
        profile=profile,
        to_call=to_call,
        stack=state.bot_stack,
        pot=state.pot + state.player_bet + state.bot_bet,
        rng=random.Random((state.bot_seed or 0) + state.actions_taken),
    )
    if state.player_stack == 0 and to_call and decision.action == "raise":
        decision = BotDecision("call", min(to_call, state.bot_stack))
    if decision.action == "fold":
        state.bot_acted = True
        return "fold", 0
    if decision.action == "call":
        payment = min(to_call, state.bot_stack)
        state.bot_stack -= payment
        state.bot_bet += payment
        state.bot_contributions += payment
        state.bot_acted = True
        return "call", payment
    if decision.action == "raise":
        decision = BotDecision(
            "raise",
            max(decision.amount, state.minimum_raise, state.big_blind, 1),
        )
        payment = to_call + decision.amount
        if payment > state.bot_stack or decision.amount <= 0:
            if to_call:
                payment = min(to_call, state.bot_stack)
                state.bot_stack -= payment
                state.bot_bet += payment
                state.bot_contributions += payment
                state.bot_acted = True
                return "call", payment
            state.bot_acted = True
            return "check", 0
        state.bot_stack -= payment
        state.bot_bet += payment
        state.bot_contributions += payment
        state.minimum_raise = max(state.minimum_raise, decision.amount)
        return "raise", max(0, payment - to_call)
    state.bot_acted = True
    return "check", 0


def _ensure_contribution_tracking(state: GameState) -> None:
    if state.player_contributions or state.bot_contributions:
        return
    if state.pot == 0 and state.player_bet == 0 and state.bot_bet == 0:
        return
    state.player_contributions = state.pot // 2 + state.player_bet
    state.bot_contributions = state.pot - state.pot // 2 + state.bot_bet


def _advance_street(state: GameState) -> None:
    state.pot += state.player_bet + state.bot_bet
    state.player_bet = 0
    state.bot_bet = 0
    state.player_acted = False
    state.bot_acted = False
    state.minimum_raise = state.big_blind

    next_stage = {"pre-flop": "flop", "flop": "turn", "turn": "river"}
    if state.stage == "river":
        _showdown(state)
        return

    state.stage = next_stage[state.stage]
    new_cards, remaining_deck = deal_community_cards(
        [card.to_card() for card in state.deck],
        "flop" if state.stage == "flop" else state.stage,
    )
    state.community_cards.extend(CardModel.from_card(card) for card in new_cards)
    state.deck = [CardModel.from_card(card) for card in remaining_deck]


def _complete_all_in(state: GameState) -> None:
    state.pot += state.player_bet + state.bot_bet
    state.player_bet = 0
    state.bot_bet = 0
    while state.status == "active":
        _advance_street(state)


def _showdown(state: GameState) -> None:
    player_rank = evaluate_hand(
        [card.to_card() for card in state.player_hole + state.community_cards]
    )
    bot_rank = evaluate_hand(
        [card.to_card() for card in state.bot_hole + state.community_cards]
    )
    winner = (
        "player"
        if player_rank > bot_rank
        else "bot"
        if bot_rank > player_rank
        else "tie"
    )
    _finish_hand(state, winner)


def _finish_hand(state: GameState, winner: Literal["player", "bot", "tie"]) -> None:
    total_pot = state.pot + state.player_bet + state.bot_bet
    player_payout, bot_payout = allocate_two_player_pot(
        state.player_contributions,
        state.bot_contributions,
        winner,
    )
    state.pot = total_pot
    state.player_bet = 0
    state.bot_bet = 0
    state.player_stack += player_payout
    state.bot_stack += bot_payout
    state.winner = winner
    state.status = "complete"
    state.turn = "complete"


if PUBLIC_DIRECTORY.is_dir():
    app.mount("/", StaticFiles(directory=PUBLIC_DIRECTORY, html=True), name="public")
