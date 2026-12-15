import pytest
from fastapi.testclient import TestClient

from api.index import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def start_hand(client: TestClient, **overrides: object) -> dict:
    request = {"player_name": "Тестовый игрок", "seed": 17, **overrides}
    response = client.post("/api/new-hand", json=request)
    assert response.status_code == 200
    return response.json()["state"]


def test_health_and_profiles_endpoints(client: TestClient) -> None:
    health_response = client.get("/api/health")
    profiles_response = client.get("/api/profiles")

    assert health_response.json() == {"status": "ok"}
    assert set(profiles_response.json()["profiles"]) == {
        "cautious",
        "balanced",
        "aggressive",
    }


def test_new_hand_is_reproducible_and_returns_complete_deck(client: TestClient) -> None:
    first = start_hand(client, player_name="  Алекс  ")
    second = start_hand(client, player_name="Алекс")

    assert first == second
    assert first["player_name"] == "Алекс"
    assert len(first["player_hole"]) == len(first["bot_hole"]) == 2
    assert len(first["deck"]) == 48
    assert first["stage"] == "pre-flop"
    assert first["player_bet"] == 10
    assert first["bot_bet"] == 20
    assert first["player_stack"] == 990
    assert first["bot_stack"] == 980


@pytest.mark.parametrize(
    ("body", "status_code"),
    [
        ({"player_name": "   "}, 422),
        ({"player_name": "Игрок", "profile_id": "unknown"}, 400),
        ({"player_name": "Игрок", "starting_stack": 0}, 422),
    ],
)
def test_new_hand_rejects_invalid_input(
    client: TestClient, body: dict, status_code: int
) -> None:
    response = client.post("/api/new-hand", json=body)

    assert response.status_code == status_code


def test_call_advances_preflop_to_flop(client: TestClient) -> None:
    state = start_hand(client)

    response = client.post("/api/action", json={"state": state, "action": "call"})

    assert response.status_code == 200
    updated = response.json()["state"]
    assert updated["stage"] == "flop"
    assert len(updated["community_cards"]) == 3
    assert len(updated["deck"]) == 45
    assert updated["pot"] == 40


def test_saved_state_without_contribution_fields_is_compatible(
    client: TestClient,
) -> None:
    state = start_hand(client)
    call_response = client.post(
        "/api/action", json={"state": state, "action": "call"}
    )
    state = call_response.json()["state"]
    state.pop("player_contributions")
    state.pop("bot_contributions")

    response = client.post("/api/action", json={"state": state, "action": "check"})

    assert response.status_code == 200
    updated = response.json()["state"]
    assert updated["player_contributions"] >= 20
    assert updated["bot_contributions"] >= 20


def test_all_in_call_runs_the_remaining_board_and_settles_chips(
    client: TestClient,
) -> None:
    state = start_hand(client, starting_stack=20, profile_id="aggressive")

    response = client.post(
        "/api/action",
        json={"state": state, "action": "call"},
    )

    assert response.status_code == 200
    result = response.json()["state"]
    assert result["status"] == "complete"
    assert result["stage"] == "river"
    assert len(result["community_cards"]) == 5
    assert result["player_stack"] + result["bot_stack"] == 40


def test_raise_below_minimum_is_rejected(client: TestClient) -> None:
    state = start_hand(client)

    response = client.post(
        "/api/action",
        json={"state": state, "action": "raise", "amount": 19},
    )

    assert response.status_code == 400
    assert "at least 20" in response.json()["detail"]


def test_illegal_check_and_oversized_raise_are_rejected(client: TestClient) -> None:
    state = start_hand(client)
    state["bot_bet"] = 20
    state["bot_stack"] -= 20
    state["bot_acted"] = True

    check_response = client.post(
        "/api/action", json={"state": state, "action": "check"}
    )
    raise_response = client.post(
        "/api/action",
        json={"state": state, "action": "raise", "amount": 1000},
    )

    assert check_response.status_code == 400
    assert raise_response.status_code == 400


def test_duplicate_cards_in_submitted_state_are_rejected(client: TestClient) -> None:
    state = start_hand(client)
    state["bot_hole"][0] = state["player_hole"][0]

    response = client.post("/api/action", json={"state": state, "action": "check"})

    assert response.status_code == 422


def test_hand_can_reach_showdown_and_preserves_chip_total(client: TestClient) -> None:
    state = start_hand(client, starting_stack=1000)
    response = None

    for _ in range(12):
        if state["status"] == "complete":
            break
        to_call = max(state["player_bet"], state["bot_bet"]) - state["player_bet"]
        action = (
            "fold"
            if to_call >= state["player_stack"] and to_call
            else ("call" if to_call else "check")
        )
        response = client.post("/api/action", json={"state": state, "action": action})
        assert response.status_code == 200, response.text
        state = response.json()["state"]

    assert state["status"] == "complete"
    assert state["winner"] in {"player", "bot", "tie"}
    assert state["player_stack"] + state["bot_stack"] == 2000


def test_local_static_frontend_is_served(client: TestClient) -> None:
    page_response = client.get("/")
    script_response = client.get("/app.js")

    assert page_response.status_code == 200
    assert "Heads-up table" in page_response.text
    assert script_response.status_code == 200
    assert "requestJson" in script_response.text
