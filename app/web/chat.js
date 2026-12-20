(() => {
  "use strict";

  const form = document.getElementById("chatForm");
  const textarea = document.getElementById("message");
  const emailInput = document.getElementById("email");
  const sendButton = document.getElementById("sendButton");
  const messages = document.getElementById("messages");
  const welcome = document.getElementById("welcome");
  const scrollArea = document.getElementById("chatScroll");
  const newChat = document.getElementById("newChat");
  const newChatMobile = document.getElementById("newChatMobile");

  let busy = false;
  let pendingRefund = null;

  const statusText = {
    ok: "Готово",
    completed: "Выполнено",
    confirmation_required: "Ждёт подтверждения",
    needs_email: "Нужен email",
    needs_order_id: "Нужен номер заказа",
    denied: "По правилам недоступно",
    not_found: "Не найдено",
    already_issued: "Уже выдан",
    blocked: "Запрос отклонён",
    unsupported: "Вне темы магазина",
    provider_error: "Сервис временно недоступен",
    limit_reached: "Лимит шагов",
  };

  function timeNow() {
    return new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" }).format(new Date());
  }

  function scrollToLatest() {
    requestAnimationFrame(() => { scrollArea.scrollTop = scrollArea.scrollHeight; });
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function appendMessage(role, text, result = null) {
    welcome.classList.add("is-hidden");
    const row = element("div", `message-row ${role}${result?.status === "provider_error" ? " error" : ""}`);
    if (role === "assistant") row.append(element("div", "message-avatar", "✳"));
    const content = element("div", "message-content");
    const bubble = element("div", "message-bubble", text);
    content.append(bubble);

    const meta = element("div", "message-meta");
    meta.append(element("span", "", timeNow()));
    if (result) {
      meta.append(element("span", "meta-dot"));
      meta.append(element("span", "", statusText[result.status] || result.status || "Ответ"));
      if (result.source) {
        meta.append(element("span", "meta-dot"));
        meta.append(element("span", "source-chip", result.source));
      }
      if (result.request_id) row.title = `Запрос: ${result.request_id}`;
    }
    content.append(meta);
    row.append(content);
    messages.append(row);
    scrollToLatest();
    return row;
  }

  function appendTyping() {
    welcome.classList.add("is-hidden");
    const row = element("div", "message-row assistant");
    row.append(element("div", "message-avatar", "✳"));
    const content = element("div", "message-content");
    const bubble = element("div", "message-bubble typing-bubble");
    for (let i = 0; i < 3; i += 1) bubble.append(document.createElement("i"));
    bubble.setAttribute("aria-label", "Ассистент думает");
    content.append(bubble);
    row.append(content);
    messages.append(row);
    scrollToLatest();
    return row;
  }

  function clearPendingRefund() {
    pendingRefund = null;
    document.querySelectorAll(".confirmation").forEach((node) => node.remove());
  }

  function showRefundConfirmation(row, originalMessage, originalEmail, answer, token) {
    const content = row.querySelector(".message-content");
    const card = element("div", "confirmation");
    card.append(element("div", "confirmation-head", "Нужно ваше решение"));
    card.append(element("p", "", "Проверьте сумму и заказ в ответе выше. Деньги вернутся только после вашего подтверждения."));
    const actions = element("div", "confirmation-actions");
    const amount = answer.match(/возврат\s+([\d\s]+\s*₽)/i);
    const confirmButton = element("button", "confirm-yes", amount ? `Подтвердить возврат ${amount[1].trim()}` : "Подтвердить возврат");
    confirmButton.type = "button";
    const cancelButton = element("button", "confirm-no", "Отмена");
    cancelButton.type = "button";
    actions.append(confirmButton, cancelButton);
    card.append(actions);
    content.append(card);
    pendingRefund = { message: originalMessage, email: originalEmail, token };

    confirmButton.addEventListener("click", () => {
      if (!pendingRefund || busy) return;
      const request = pendingRefund;
      clearPendingRefund();
      void sendMessage(request.message, { confirm: true, email: request.email, token: request.token, visibleText: "Подтверждаю возврат" });
    });
    cancelButton.addEventListener("click", () => {
      clearPendingRefund();
      appendMessage("assistant", "Хорошо, возврат не оформлен. Можете задать другой вопрос.");
    });
    scrollToLatest();
  }

  async function sendMessage(rawText, options = {}) {
    const text = rawText.trim();
    if (!text || busy) return;
    const requestEmail = options.email ?? emailInput.value.trim();
    if (!options.confirm) clearPendingRefund();
    appendMessage("user", options.visibleText || text);
    textarea.value = "";
    resizeTextarea();
    busy = true;
    sendButton.disabled = true;
    textarea.disabled = true;
    const typing = appendTyping();

    try {
      const response = await fetch("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, email: requestEmail || null, confirm: Boolean(options.confirm), confirmation_token: options.token || null }),
      });
      const data = await response.json();
      typing.remove();
      if (!response.ok) {
        const detail = typeof data.detail === "string" ? data.detail : "Не удалось обработать запрос. Попробуйте ещё раз.";
        appendMessage("assistant", detail, { status: "provider_error" });
        return;
      }
      let displayAnswer = data.answer || "Ответ пока недоступен.";
      if (data.status === "confirmation_required") {
        displayAnswer = displayAnswer.replace(/Подтвердите действие\.?/i, "Подтвердите возврат кнопкой ниже.");
      } else if (data.status === "unsupported") {
        displayAnswer = "Я помогаю с курсами, заказами, сертификатами и возвратами. Если вопрос о другом, напишите на support@example.com.";
      }
      const row = appendMessage("assistant", displayAnswer, data);
      if (data.status === "confirmation_required" && data.confirmation_token) showRefundConfirmation(row, text, requestEmail, data.answer || "", data.confirmation_token);
      if (data.status === "needs_email") emailInput.focus();
      if (data.status === "needs_order_id") textarea.focus();
    } catch (_error) {
      typing.remove();
      appendMessage("assistant", "Не получилось связаться с сервисом. Проверьте соединение и попробуйте ещё раз.", { status: "provider_error" });
    } finally {
      busy = false;
      sendButton.disabled = false;
      textarea.disabled = false;
      if (document.activeElement !== emailInput) textarea.focus();
    }
  }

  function resizeTextarea() {
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 150)}px`;
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void sendMessage(textarea.value);
  });
  textarea.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  textarea.addEventListener("input", resizeTextarea);
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => { void sendMessage(button.dataset.prompt || ""); });
  });
  function resetChat() {
    if (busy) return;
    clearPendingRefund();
    messages.replaceChildren();
    welcome.classList.remove("is-hidden");
    textarea.value = "";
    resizeTextarea();
    scrollArea.scrollTop = 0;
    textarea.focus();
  }
  newChat.addEventListener("click", resetChat);
  newChatMobile.addEventListener("click", resetChat);

  fetch("/version")
    .then((response) => response.ok ? response.json() : null)
    .then((data) => {
      if (data?.model_version) document.getElementById("sideModel").textContent = data.model_version;
    })
    .catch(() => {});
})();
