"use strict";

const SESSION_KEY = "heads-up-poker-v1";
const PROFILE_DESCRIPTIONS = {
  cautious: "Предпочитает сильные руки и избегает лишнего риска.",
  balanced: "Сочетает осторожную игру с возможностью блефа.",
  aggressive: "Чаще повышает ставки и готов принимать риск.",
};
const STAGE_LABELS = {
  "pre-flop": "ПРЕ-ФЛОП",
  flop: "ФЛОП",
  turn: "ТЁРН",
  river: "РИВЕР",
};
const SUIT_GLYPHS = {
  clubs: "♣",
  diamonds: "♦",
  hearts: "♥",
  spades: "♠",
};
const RANK_LABELS = {
  11: "J",
  12: "Q",
  13: "K",
  14: "A",
};

const elements = {
  workspace: document.querySelector(".workspace"),
  setupDetails: document.querySelector("#setup-details"),
  setupForm: document.querySelector("#setup-form"),
  playerName: document.querySelector("#player-name"),
  profileId: document.querySelector("#profile-id"),
  profileDescription: document.querySelector("#profile-description"),
  startingStack: document.querySelector("#starting-stack"),
  setupError: document.querySelector("#setup-error"),
  newHandButton: document.querySelector("#new-hand-button"),
  gameSection: document.querySelector("#game-section"),
  emptyTable: document.querySelector("#empty-table"),
  gameStatus: document.querySelector("#game-status"),
  statusDot: document.querySelector(".status-dot"),
  playerLabel: document.querySelector("#player-label"),
  playerStack: document.querySelector("#player-stack"),
  botStack: document.querySelector("#bot-stack"),
  potValue: document.querySelector("#pot-value"),
  playerBet: document.querySelector("#player-bet"),
  botBet: document.querySelector("#bot-bet"),
  playerCards: document.querySelector("#player-cards"),
  botCards: document.querySelector("#bot-cards"),
  communityCards: document.querySelector("#community-cards"),
  stageLabel: document.querySelector("#stage-label"),
  blindsLabel: document.querySelector("#blinds-label"),
  actionStatus: document.querySelector("#action-status"),
  actionControls: document.querySelector("#action-controls"),
  foldButton: document.querySelector("#fold-button"),
  checkButton: document.querySelector("#check-button"),
  callButton: document.querySelector("#call-button"),
  callLabel: document.querySelector("#call-label"),
  raiseForm: document.querySelector("#raise-form"),
  raiseAmount: document.querySelector("#raise-amount"),
  actionError: document.querySelector("#action-error"),
  handResult: document.querySelector("#hand-result"),
  statsGames: document.querySelector("#stats-games"),
  statsWins: document.querySelector("#stats-wins"),
  statsWinRate: document.querySelector("#stats-win-rate"),
};

let gameState = null;
let stats = { games: 0, wins: 0 };
let gameSettings = { playerName: "", profileId: "balanced", startingStack: 1000 };
let busy = false;

function syncWorkspaceLayout() {
  elements.workspace.classList.toggle("setup-collapsed", !elements.setupDetails.open);
}

function formatChips(amount) {
  return new Intl.NumberFormat("ru-RU").format(amount);
}

function showError(element, message) {
  element.textContent = message;
  element.hidden = false;
}

function clearError(element) {
  element.textContent = "";
  element.hidden = true;
}

function apiErrorMessage(payload, fallback) {
  const detail = payload && payload.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => item.msg || "Проверьте введённые данные.")
      .join(" ");
  }
  return fallback;
}

async function requestJson(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Не удалось связаться с сервером. Проверьте соединение и попробуйте ещё раз.");
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(apiErrorMessage(payload, `Ошибка сервера (${response.status}).`));
  }
  return payload;
}

function saveSession() {
  try {
    localStorage.setItem(SESSION_KEY, JSON.stringify({ gameState, stats, gameSettings }));
  } catch {
    throw new Error("Не удалось сохранить игру в браузере. Проверьте настройки хранилища.");
  }
}

function isValidGameState(state) {
  const stages = {
    "pre-flop": 0,
    flop: 3,
    turn: 4,
    river: 5,
  };
  if (
    !state ||
    typeof state !== "object" ||
    typeof state.player_name !== "string" ||
    !Array.isArray(state.player_hole) ||
    state.player_hole.length !== 2 ||
    !Array.isArray(state.bot_hole) ||
    state.bot_hole.length !== 2 ||
    !Array.isArray(state.community_cards) ||
    !Array.isArray(state.deck) ||
    state.community_cards.length !== stages[state.stage] ||
    !state.player_name.trim() ||
    !["cautious", "balanced", "aggressive"].includes(state.profile_id) ||
    !["active", "complete"].includes(state.status) ||
    !Object.prototype.hasOwnProperty.call(stages, state.stage)
  ) {
    return false;
  }

  const allCards = [
    ...state.player_hole,
    ...state.bot_hole,
    ...state.community_cards,
    ...state.deck,
  ];
  const validCards = allCards.every(
    (card) =>
      Number.isInteger(card.rank) &&
      card.rank >= 2 &&
      card.rank <= 14 &&
      ["clubs", "diamonds", "hearts", "spades"].includes(card.suit),
  );
  const cardIds = allCards.map((card) => `${card.rank}:${card.suit}`);
  const validNumbers = [
    state.player_stack,
    state.bot_stack,
    state.pot,
    state.player_bet,
    state.bot_bet,
  ].every((value) => Number.isInteger(value) && value >= 0);
  return validCards && validNumbers && cardIds.length === 52 && new Set(cardIds).size === 52;
}

function restoreSession() {
  let stored;
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    if (!raw) {
      return;
    }
    stored = JSON.parse(raw);
  } catch {
    showError(elements.setupError, "Не удалось прочитать сохранённую игру. Очистите данные сайта и обновите страницу.");
    return;
  }

  if (!stored || typeof stored !== "object") {
    showError(elements.setupError, "Сохранённые данные игры повреждены. Очистите данные сайта и обновите страницу.");
    return;
  }
  if (stored.stats !== undefined) {
    const validStats =
      stored.stats &&
      Number.isInteger(stored.stats.games) &&
      stored.stats.games >= 0 &&
      Number.isInteger(stored.stats.wins) &&
      stored.stats.wins >= 0 &&
      stored.stats.wins <= stored.stats.games;
    if (validStats) {
      stats = stored.stats;
    } else {
      showError(elements.setupError, "Сохранённая статистика повреждена и не была загружена.");
    }
  }
  if (stored.gameState && isValidGameState(stored.gameState)) {
    gameState = stored.gameState;
    const savedSettings = stored.gameSettings;
    const validSettings =
      savedSettings &&
      typeof savedSettings.playerName === "string" &&
      savedSettings.playerName.trim().length > 0 &&
      savedSettings.playerName.length <= 40 &&
      ["cautious", "balanced", "aggressive"].includes(savedSettings.profileId) &&
      Number.isInteger(savedSettings.startingStack) &&
      savedSettings.startingStack > 0 &&
      savedSettings.startingStack <= 1000000;
    if (validSettings) {
      gameSettings = savedSettings;
    } else {
      gameSettings = {
        playerName: gameState.player_name,
        profileId: gameState.profile_id,
        startingStack: Math.max(gameState.player_stack, gameState.bot_stack, 1),
      };
      if (savedSettings) {
        showError(elements.setupError, "Настройки сохранённой игры повреждены и были восстановлены.");
      }
    }
    elements.playerName.value = gameSettings.playerName;
    elements.profileId.value = gameSettings.profileId;
    elements.startingStack.value = gameSettings.startingStack;
    elements.setupDetails.open = false;
    syncWorkspaceLayout();
    renderGame();
  } else if (stored.gameState) {
    showError(elements.setupError, "Сохранённая игра повреждена и не была загружена.");
  }
}

function setBusy(nextBusy) {
  busy = nextBusy;
  elements.newHandButton.disabled = nextBusy;
  updateActionControls();
}

function makeCard(card, faceDown = false) {
  const element = document.createElement("span");
  if (faceDown) {
    element.className = "playing-card playing-card--back";
    element.setAttribute("aria-label", "Закрытая карта");
    element.textContent = "✦";
    return element;
  }

  const isRed = card.suit === "hearts" || card.suit === "diamonds";
  element.className = `playing-card${isRed ? " playing-card--red" : ""}`;
  const rank = RANK_LABELS[card.rank] || String(card.rank);
  const suit = SUIT_GLYPHS[card.suit];
  element.setAttribute("aria-label", `${rank} ${suit}`);

  const corner = document.createElement("span");
  corner.className = "card-corner";
  const rankLabel = document.createElement("span");
  rankLabel.textContent = rank;
  const suitLabel = document.createElement("small");
  suitLabel.textContent = suit;
  corner.append(rankLabel, suitLabel);

  const largeSuit = document.createElement("span");
  largeSuit.className = "card-suit-large";
  largeSuit.setAttribute("aria-hidden", "true");
  largeSuit.textContent = suit;
  element.append(corner, largeSuit);
  return element;
}

function renderCards(container, cards, faceDown = false) {
  container.replaceChildren(...cards.map((card) => makeCard(card, faceDown)));
}

function renderBet(element, amount) {
  element.hidden = !amount;
  element.textContent = amount ? `◉ ${formatChips(amount)}` : "";
}

function amountToCall() {
  if (!gameState) {
    return 0;
  }
  return Math.max(gameState.player_bet, gameState.bot_bet) - gameState.player_bet;
}

function updateActionControls() {
  if (!gameState || gameState.status !== "active") {
    elements.actionControls.hidden = true;
    return;
  }

  elements.actionControls.hidden = false;
  const toCall = amountToCall();
  const canCall = toCall > 0 && gameState.player_stack > 0;
  const raiseCapacity = gameState.player_stack - toCall;
  const minimumRaise = Math.max(
    1,
    gameState.minimum_raise || gameState.big_blind || 1,
  );
  elements.foldButton.disabled = busy;
  elements.checkButton.disabled = busy || toCall > 0;
  elements.callButton.disabled = busy || !canCall;
  elements.callLabel.textContent = toCall
    ? `Колл ${formatChips(toCall)}`
    : "Колл";
  elements.raiseAmount.min = String(minimumRaise);
  elements.raiseAmount.max = String(Math.max(0, raiseCapacity));
  elements.raiseAmount.disabled = busy || raiseCapacity < minimumRaise;
  elements.raiseForm.querySelector("button").disabled =
    busy || raiseCapacity < minimumRaise;
}

function renderStats() {
  elements.statsGames.textContent = formatChips(stats.games);
  elements.statsWins.textContent = formatChips(stats.wins);
  elements.statsWinRate.textContent = stats.games
    ? `${Math.round((stats.wins / stats.games) * 100)}%`
    : "—";
}

function renderGame() {
  if (!gameState) {
    renderStats();
    return;
  }
  elements.emptyTable.hidden = true;
  elements.gameSection.hidden = false;
  elements.statusDot.classList.toggle("is-live", gameState.status === "active");
  elements.gameStatus.textContent =
    gameState.status === "active" ? "Раздача в игре" : "Раздача завершена";
  elements.playerLabel.textContent = gameState.player_name;
  elements.playerStack.textContent = formatChips(gameState.player_stack);
  elements.botStack.textContent = formatChips(gameState.bot_stack);
  elements.potValue.textContent = formatChips(
    gameState.pot + gameState.player_bet + gameState.bot_bet,
  );
  elements.stageLabel.textContent = STAGE_LABELS[gameState.stage] || gameState.stage;
  elements.blindsLabel.textContent =
    gameState.small_blind && gameState.big_blind
      ? `Блайнды ${formatChips(gameState.small_blind)} / ${formatChips(gameState.big_blind)}`
      : "Блайнды не используются";

  renderCards(elements.communityCards, gameState.community_cards);
  renderCards(elements.playerCards, gameState.player_hole);
  renderCards(
    elements.botCards,
    gameState.bot_hole,
    gameState.status !== "complete",
  );
  renderBet(elements.playerBet, gameState.player_bet);
  renderBet(elements.botBet, gameState.bot_bet);

  if (gameState.status === "complete") {
    elements.actionStatus.textContent = "Раздача завершена. Можешь начать новую.";
    const resultText = {
      player: "Ты выиграл раздачу!",
      bot: "Бот выиграл раздачу.",
      tie: "Ничья — банк разделён.",
    }[gameState.winner] || "Раздача завершена.";
    elements.handResult.textContent = resultText;
    elements.handResult.hidden = false;
  } else {
    elements.actionStatus.textContent = "Твой ход. Выбери действие.";
    elements.handResult.hidden = true;
  }

  updateActionControls();
  renderStats();
}

async function loadProfiles() {
  try {
    const response = await requestJson("/api/profiles");
    const profiles = response.profiles || {};
    for (const [profileId, profile] of Object.entries(profiles)) {
      const option = elements.profileId.querySelector(`option[value="${profileId}"]`);
      if (option) {
        option.textContent = profile.name;
      }
    }
  } catch (error) {
    showError(elements.setupError, `Не удалось загрузить профили ботов. ${error.message}`);
  }
  updateProfileDescription();
}

function updateProfileDescription() {
  elements.profileDescription.textContent =
    PROFILE_DESCRIPTIONS[elements.profileId.value] || "Выбранный стиль игры бота.";
}

async function startNewHand(event) {
  event.preventDefault();
  clearError(elements.setupError);

  if (!elements.setupForm.reportValidity()) {
    return;
  }
  const playerName = elements.playerName.value.trim();
  const startingStack = Number(elements.startingStack.value);
  if (!playerName || !Number.isInteger(startingStack) || startingStack <= 0) {
    showError(elements.setupError, "Укажите имя и положительный целый стартовый стек.");
    return;
  }

  setBusy(true);
  try {
    const response = await requestJson("/api/new-hand", {
      method: "POST",
      body: JSON.stringify({
        player_name: playerName,
        profile_id: elements.profileId.value,
        starting_stack: startingStack,
      }),
    });
    gameState = response.state;
    gameSettings = {
      playerName,
      profileId: elements.profileId.value,
      startingStack,
    };
    elements.setupDetails.open = false;
    syncWorkspaceLayout();
    elements.actionStatus.textContent = "Твой ход. Чек или повышение — решай сам.";
    clearError(elements.actionError);
    elements.raiseAmount.value = "";
    renderGame();
    saveSession();
  } catch (error) {
    showError(elements.setupError, error.message);
  } finally {
    setBusy(false);
  }
}

async function performAction(action, amount) {
  if (!gameState || busy) {
    return;
  }
  clearError(elements.actionError);
  setBusy(true);
  try {
    const response = await requestJson("/api/action", {
      method: "POST",
      body: JSON.stringify({
        state: gameState,
        action,
        ...(amount === undefined ? {} : { amount }),
      }),
    });
    const wasActive = gameState.status === "active";
    gameState = response.state;
    if (wasActive && gameState.status === "complete") {
      stats.games += 1;
      if (gameState.winner === "player") {
        stats.wins += 1;
      }
    }
    elements.raiseAmount.value = "";
    renderGame();
    elements.actionStatus.textContent = response.message;
    saveSession();
  } catch (error) {
    showError(elements.actionError, error.message);
  } finally {
    setBusy(false);
  }
}

elements.setupForm.addEventListener("submit", startNewHand);
elements.setupDetails.addEventListener("toggle", syncWorkspaceLayout);
elements.profileId.addEventListener("change", updateProfileDescription);
elements.actionControls.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (button && !button.disabled) {
    performAction(button.dataset.action);
  }
});
elements.raiseForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!elements.raiseForm.reportValidity()) {
    return;
  }
  const amount = Number(elements.raiseAmount.value);
  const maxAmount = Number(elements.raiseAmount.max);
  const minimumRaise = Number(elements.raiseAmount.min);
  if (
    !Number.isInteger(amount) ||
    amount < minimumRaise ||
    amount > maxAmount
  ) {
    showError(
      elements.actionError,
      `Сумма повышения должна быть от ${formatChips(minimumRaise)} до ${formatChips(maxAmount)}.`,
    );
    return;
  }
  performAction("raise", amount);
});

loadProfiles();
restoreSession();
syncWorkspaceLayout();
renderStats();
