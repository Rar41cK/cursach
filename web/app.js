"use strict";

const $ = (id) => document.getElementById(id);
const status = {pending: "На маршрутизации", queued: "В очереди", in_progress: "В работе", closed: "Закрыта"};
const queues = {network: "Сетевая поддержка", identity: "Управление доступом", applications: "Поддержка ПО", general: "Общая поддержка", major_incidents: "Координация массовых сбоев"};
const actions = {created: "Заявка создана", routed: "Назначены очередь и приоритет", in_progress: "Заявка принята в работу", closed: "Заявка закрыта"};
let token = sessionStorage.getItem("helpdesk-token");
let account = null;
let selected = null;
let busy = false;

function element(tag, text, className) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (className) item.className = className;
  return item;
}

function flash(message = "", error = false) {
  const box = $("flash");
  box.textContent = message;
  box.classList.toggle("error", error);
  box.hidden = !message;
}

function showAccount(value) {
  account = value;
  selected = null;
  $("detail").hidden = true;
  $("list").replaceChildren();
  $("login-panel").hidden = Boolean(account);
  $("workspace").hidden = !account;
  $("account").hidden = !account;
  if (!account) {
    token = null;
    sessionStorage.removeItem("helpdesk-token");
    return;
  }
  const operator = account.role === "operator";
  $("role").textContent = operator ? "Оператор" : "Пользователь";
  $("compose-panel").hidden = operator;
  $("workspace-title").textContent = operator ? "Очередь поддержки" : "Мои заявки";
}

async function api(path, method = "GET", data) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (data) headers["Content-Type"] = "application/json";
  const response = await fetch("/api" + path, { method, headers, body: JSON.stringify(data) });
  if (response.status === 204) return;
  let result;
  try { result = await response.json(); } catch { result = {}; }
  if (!response.ok) {
    if (response.status === 401 && path !== "/login") showAccount(null);
    throw new Error(typeof result.detail === "string" ? result.detail : "Запрос не выполнен. Проверьте поля и повторите.");
  }
  return result;
}

const priority = (value) => ({normal: "обычный", high: "высокий"}[value] || "ожидается");

async function displayTicket(id) {
  const ticket = await api("/tickets/" + id);
  const panel = $("detail");
  const history = element("ul", "");
  for (const event of ticket.events) {
    const time = new Date(event.occurred_at).toLocaleString("ru-RU");
    history.append(element("li", time + " — " + (actions[event.action] || event.action) + " (" + event.actor + ")"));
  }
  panel.replaceChildren(
    element("h2", "#" + ticket.id + " " + ticket.title),
    element("p", ticket.description, "description"),
    element("p", status[ticket.status] + " · " + (queues[ticket.queue] || "Очередь ожидается") + " · Приоритет " + priority(ticket.priority)),
    element("p", "Автор: " + ticket.owner + (ticket.operator ? " · Оператор: " + ticket.operator : ""), "muted"),
    element("h3", "История"),
    history,
  );
  if (account.role === "operator" && ["queued", "in_progress"].includes(ticket.status)) {
    const take = ticket.status === "queued";
    const button = element("button", take ? "Взять в работу" : "Закрыть заявку");
    button.addEventListener("click", () => run(async () => {
      button.disabled = true;
      try {
        await api("/tickets/" + id, "PATCH", {status: take ? "in_progress" : "closed"});
        await refresh();
      } finally { button.disabled = false; }
    }));
    panel.append(button);
  }
  panel.hidden = false;
}

async function refresh() {
  const tickets = await api("/tickets");
  const list = $("list");
  list.replaceChildren();
  if (!tickets.length) list.append(element("p", "Заявок пока нет.", "empty muted"));
  for (const ticket of tickets) {
    const row = element("button", "", "ticket");
    row.setAttribute("aria-current", String(selected === ticket.id));
    const label = element("span", "#" + ticket.id + " " + ticket.title);
    label.append(element("small", (queues[ticket.queue] || "Очередь ожидается") + " · Приоритет " + priority(ticket.priority)));
    row.append(label, element("small", status[ticket.status]));
    row.addEventListener("click", () => run(async () => {
      selected = ticket.id;
      for (const item of list.children) item.setAttribute("aria-current", String(item === row));
      await displayTicket(selected);
    }));
    list.append(row);
  }
  if (selected !== null) await displayTicket(selected);
}

async function run(operation, clear = true) {
  if (busy) return;
  busy = true;
  if (clear) flash();
  try { await operation(); } catch (error) { flash(error.message, true); } finally { busy = false; }
}

$("login").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const form = event.target;
    const result = await api("/login", "POST", Object.fromEntries(new FormData(form)));
    token = result.token;
    sessionStorage.setItem("helpdesk-token", token);
    form.reset();
    showAccount(result);
    await refresh();
  });
});
$("create").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const form = event.target;
    const ticket = await api("/tickets", "POST", Object.fromEntries(new FormData(form)));
    selected = ticket.id;
    form.reset();
    flash("Заявка #" + ticket.id + " создана.");
    await refresh();
  });
});
$("logout").addEventListener("click", () => run(async () => {
  await api("/session", "DELETE");
  showAccount(null);
}));
$("refresh").addEventListener("click", () => run(refresh));
if (token) run(async () => {
  showAccount(await api("/me"));
  await refresh();
});
