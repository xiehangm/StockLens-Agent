const API_BASE = window.localStorage.getItem("STOCK_AGENT_API_BASE") || "http://localhost:8000";

const state = {
  activeView: "market",
  conversationId: null,
  currentQuote: null,
  dashboard: null,
  streaming: false,
};

const els = {
  providerText: document.querySelector("#providerText"),
  refreshDashboard: document.querySelector("#refreshDashboard"),
  marketTab: document.querySelector("#marketTab"),
  chatTab: document.querySelector("#chatTab"),
  marketView: document.querySelector("#marketView"),
  chatView: document.querySelector("#chatView"),
  marketSearchForm: document.querySelector("#marketSearchForm"),
  symbolInput: document.querySelector("#symbolInput"),
  quoteButton: document.querySelector("#quoteButton"),
  analyzeCurrentButton: document.querySelector("#analyzeCurrentButton"),
  marketNotice: document.querySelector("#marketNotice"),
  quoteSymbol: document.querySelector("#quoteSymbol"),
  quoteTime: document.querySelector("#quoteTime"),
  priceValue: document.querySelector("#priceValue"),
  changeValue: document.querySelector("#changeValue"),
  volumeValue: document.querySelector("#volumeValue"),
  previousCloseValue: document.querySelector("#previousCloseValue"),
  priceChart: document.querySelector("#priceChart"),
  searchHistoryCount: document.querySelector("#searchHistoryCount"),
  searchHistoryList: document.querySelector("#searchHistoryList"),
  conversationList: document.querySelector("#conversationList"),
  newConversationButton: document.querySelector("#newConversationButton"),
  conversationTitle: document.querySelector("#conversationTitle"),
  conversationMeta: document.querySelector("#conversationMeta"),
  chatSymbolInput: document.querySelector("#chatSymbolInput"),
  chatLog: document.querySelector("#chatLog"),
  chatForm: document.querySelector("#chatForm"),
  messageInput: document.querySelector("#messageInput"),
  sendButton: document.querySelector("#sendButton"),
};

function formatNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "-";
  return new Intl.NumberFormat("zh-CN", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(Number(value));
}

function formatDate(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN");
}

function displayText(value, fallback) {
  const text = String(value || "").trim();
  if (!text || /^\?+$/.test(text)) return fallback;
  return text;
}

function normalizeInput(input) {
  return input.value.trim().toUpperCase();
}

function switchView(view) {
  state.activeView = view;
  const marketActive = view === "market";
  els.marketTab.classList.toggle("active", marketActive);
  els.chatTab.classList.toggle("active", !marketActive);
  els.marketView.classList.toggle("active", marketActive);
  els.chatView.classList.toggle("active", !marketActive);
}

function setBusy(isBusy) {
  state.streaming = isBusy;
  els.sendButton.disabled = isBusy;
  els.quoteButton.disabled = isBusy;
}

function emptyHistory(text) {
  const item = document.createElement("div");
  item.className = "history-item";
  const title = document.createElement("strong");
  title.textContent = text;
  item.append(title);
  return item;
}

function addMessage(role, text, variant = "") {
  const article = document.createElement("article");
  article.className = `message ${role} ${variant}`.trim();

  const roleEl = document.createElement("div");
  roleEl.className = "message-role";
  roleEl.textContent = role === "user" ? "You" : role === "error" ? "Error" : "AI";

  const body = document.createElement("p");
  body.textContent = text;

  article.append(roleEl, body);
  els.chatLog.append(article);
  els.chatLog.scrollTop = els.chatLog.scrollHeight;
  return body;
}

function renderEmptyChat() {
  els.chatLog.replaceChildren();
  const empty = document.createElement("div");
  empty.className = "empty-state";
  empty.textContent = "暂无消息";
  els.chatLog.append(empty);
}

function setConversationHeader(title, meta) {
  els.conversationTitle.textContent = displayText(title, "新分析");
  els.conversationMeta.textContent = meta || "未保存";
}

function resetConversation() {
  state.conversationId = null;
  setConversationHeader("新分析", "未保存");
  renderEmptyChat();
  renderConversationHistory(state.dashboard?.conversations || []);
}

function jumpToAnalysis(symbol) {
  const nextSymbol = (symbol || state.currentQuote?.symbol || normalizeInput(els.symbolInput)).toUpperCase();
  if (nextSymbol) {
    els.chatSymbolInput.value = nextSymbol;
  }
  switchView("chat");
  els.messageInput.focus();
}

function parseSseBlock(block) {
  const event = { event: "message", data: "" };
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event.event = line.slice(6).trim();
    if (line.startsWith("data:")) event.data += line.slice(5).trim();
  }
  try {
    event.data = JSON.parse(event.data || "{}");
  } catch {
    event.data = {};
  }
  return event;
}

async function streamAnalysis(message, symbol) {
  setBusy(true);
  if (els.chatLog.querySelector(".empty-state")) {
    els.chatLog.replaceChildren();
  }
  addMessage("user", message);
  const assistantBody = addMessage("assistant", "");

  try {
    const response = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        symbol: symbol || null,
        conversation_id: state.conversationId,
      }),
    });

    if (!response.ok || !response.body) {
      throw new Error(`请求失败：${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        const event = parseSseBlock(block);
        if (event.event === "meta") {
          state.conversationId = event.data.conversation_id;
          setConversationHeader(message.slice(0, 28) || "新分析", `${symbol || "未指定"} · ${event.data.model}`);
        }
        if (event.event === "token") {
          assistantBody.textContent += event.data.text || "";
          els.chatLog.scrollTop = els.chatLog.scrollHeight;
        }
        if (event.event === "error") {
          assistantBody.textContent = "";
          addMessage("error", event.data.message || "流式分析失败", "error");
        }
        if (event.event === "done") {
          await loadDashboard();
        }
      }
    }
  } catch (error) {
    assistantBody.textContent = "";
    addMessage("error", error.message || "请求失败", "error");
  } finally {
    setBusy(false);
  }
}

async function fetchQuote() {
  const symbol = normalizeInput(els.symbolInput);
  if (!symbol) return;
  els.symbolInput.value = symbol;
  els.chatSymbolInput.value = symbol;
  els.marketNotice.textContent = "";
  els.quoteButton.disabled = true;

  try {
    const response = await fetch(`${API_BASE}/api/stocks/quote`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "行情请求失败");
    renderQuote(payload.data);
    await loadDashboard();
  } catch (error) {
    els.marketNotice.textContent = error.message || "行情请求失败";
  } finally {
    els.quoteButton.disabled = false;
  }
}

function renderQuote(payload) {
  state.currentQuote = payload;
  const quote = payload.quote || {};
  const change = quote.change_percent;
  els.quoteSymbol.textContent = payload.symbol || "当前搜索";
  els.quoteTime.textContent = quote.latest_trading_day || "暂无交易日";
  els.priceValue.textContent = formatNumber(quote.price);
  els.changeValue.textContent = change === null || change === undefined ? "-" : `${formatNumber(change)}%`;
  els.changeValue.className = Number(change) >= 0 ? "positive" : "negative";
  els.volumeValue.textContent = formatNumber(quote.volume, 0);
  els.previousCloseValue.textContent = formatNumber(quote.previous_close);
  els.marketNotice.textContent = payload.raw_notice || "";
  drawChart(payload.daily || []);
}

function drawChart(points) {
  const svg = els.priceChart;
  svg.replaceChildren();
  const width = 640;
  const height = 240;
  const pad = 32;
  const closes = points.map((item) => item.close).filter((value) => typeof value === "number");

  const axis = document.createElementNS("http://www.w3.org/2000/svg", "path");
  axis.setAttribute("class", "chart-axis");
  axis.setAttribute("d", `M ${pad} ${pad} V ${height - pad} H ${width - pad}`);
  svg.append(axis);

  if (closes.length < 2) {
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", String(width / 2));
    text.setAttribute("y", String(height / 2));
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("class", "chart-label");
    text.textContent = "暂无价格";
    svg.append(text);
    return;
  }

  const min = Math.min(...closes);
  const max = Math.max(...closes);
  const span = max - min || 1;
  const usableWidth = width - pad * 2;
  const usableHeight = height - pad * 2;

  const coordinates = points
    .map((item, index) => {
      const x = pad + (index / (points.length - 1)) * usableWidth;
      const y = height - pad - ((item.close - min) / span) * usableHeight;
      return [x, y];
    })
    .filter((pair) => Number.isFinite(pair[1]));

  const lineD = coordinates.map(([x, y], index) => `${index === 0 ? "M" : "L"} ${x} ${y}`).join(" ");
  const areaD = `${lineD} L ${coordinates.at(-1)[0]} ${height - pad} L ${coordinates[0][0]} ${height - pad} Z`;

  const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
  area.setAttribute("class", "chart-area");
  area.setAttribute("d", areaD);
  svg.append(area);

  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  line.setAttribute("class", "chart-line");
  line.setAttribute("d", lineD);
  svg.append(line);

  const highLabel = document.createElementNS("http://www.w3.org/2000/svg", "text");
  highLabel.setAttribute("x", String(pad));
  highLabel.setAttribute("y", "20");
  highLabel.setAttribute("class", "chart-label");
  highLabel.textContent = `高 ${formatNumber(max)}`;
  svg.append(highLabel);

  const lowLabel = document.createElementNS("http://www.w3.org/2000/svg", "text");
  lowLabel.setAttribute("x", String(pad));
  lowLabel.setAttribute("y", String(height - 8));
  lowLabel.setAttribute("class", "chart-label");
  lowLabel.textContent = `低 ${formatNumber(min)}`;
  svg.append(lowLabel);
}

function renderSearchHistory(snapshots) {
  els.searchHistoryList.replaceChildren();
  els.searchHistoryCount.textContent = snapshots.length;

  if (!snapshots.length) {
    els.searchHistoryList.append(emptyHistory("暂无记录"));
    return;
  }

  for (const snapshot of snapshots) {
    const quote = snapshot.payload?.quote || {};
    const button = document.createElement("button");
    button.className = "history-item";
    button.type = "button";
    if (snapshot.payload?.symbol === state.currentQuote?.symbol) {
      button.classList.add("active");
    }
    const title = document.createElement("strong");
    title.textContent = snapshot.symbol || snapshot.payload?.symbol || "-";
    const body = document.createElement("p");
    body.textContent = `${formatDate(snapshot.created_at)} · ${formatNumber(quote.price)}`;
    button.append(title, body);
    button.addEventListener("click", () => renderQuote(snapshot.payload));
    els.searchHistoryList.append(button);
  }
}

function renderConversationHistory(conversations) {
  els.conversationList.replaceChildren();
  if (!conversations.length) {
    els.conversationList.append(emptyHistory("暂无会话"));
    return;
  }

  for (const conversation of conversations) {
    const button = document.createElement("button");
    button.className = "history-item";
    button.type = "button";
    if (conversation.id === state.conversationId) {
      button.classList.add("active");
    }
    const title = document.createElement("strong");
    title.textContent = displayText(conversation.title, "未命名分析");
    const body = document.createElement("p");
    body.textContent = `${conversation.symbol || "未指定"} · ${formatDate(conversation.updated_at)}`;
    button.append(title, body);
    button.addEventListener("click", () => loadConversation(conversation.id));
    els.conversationList.append(button);
  }
}

function renderConversation(conversation) {
  state.conversationId = conversation.id;
  setConversationHeader(
    conversation.title,
    `${conversation.symbol || "未指定"} · ${formatDate(conversation.updated_at)}`,
  );
  if (conversation.symbol) {
    els.chatSymbolInput.value = conversation.symbol;
  }
  els.chatLog.replaceChildren();
  for (const message of conversation.messages || []) {
    addMessage(message.role, message.content, message.role === "error" ? "error" : "");
  }
  if (!conversation.messages?.length) {
    renderEmptyChat();
  }
  renderConversationHistory(state.dashboard?.conversations || []);
}

async function loadConversation(conversationId) {
  try {
    const response = await fetch(`${API_BASE}/api/conversations/${conversationId}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "读取会话失败");
    renderConversation(payload.data);
    switchView("chat");
  } catch (error) {
    els.conversationList.replaceChildren(emptyHistory(error.message || "读取失败"));
  }
}

async function loadDashboard() {
  try {
    const response = await fetch(`${API_BASE}/api/dashboard`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "读取失败");
    state.dashboard = payload.data;
    renderSearchHistory(payload.data.snapshots || []);
    renderConversationHistory(payload.data.conversations || []);

    const latestSnapshot = payload.data.snapshots?.[0]?.payload;
    if (!state.currentQuote && latestSnapshot) {
      renderQuote(latestSnapshot);
    }
  } catch {
    els.searchHistoryList.replaceChildren(emptyHistory("后端未连接"));
    els.conversationList.replaceChildren(emptyHistory("后端未连接"));
  }
}

async function loadConfig() {
  try {
    const response = await fetch(`${API_BASE}/api/config`);
    const config = await response.json();
    els.providerText.textContent = `${config.market_provider} · ${config.llm_provider} / ${config.model}`;
  } catch {
    els.providerText.textContent = "后端未连接";
  }
}

els.marketTab.addEventListener("click", () => switchView("market"));
els.chatTab.addEventListener("click", () => switchView("chat"));
els.refreshDashboard.addEventListener("click", loadDashboard);
els.newConversationButton.addEventListener("click", resetConversation);
els.analyzeCurrentButton.addEventListener("click", () => jumpToAnalysis());

els.marketSearchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await fetchQuote();
});

els.chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = els.messageInput.value.trim();
  const symbol = normalizeInput(els.chatSymbolInput);
  if (!message || state.streaming) return;
  els.chatSymbolInput.value = symbol;
  els.messageInput.value = "";
  await streamAnalysis(message, symbol);
});

for (const input of [els.symbolInput, els.chatSymbolInput]) {
  input.addEventListener("input", () => {
    input.value = input.value.toUpperCase();
  });
}

drawChart([]);
renderEmptyChat();
await loadConfig();
await loadDashboard();
