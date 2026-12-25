const $ = id => document.getElementById(id);
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const PLATFORMS = { linkedin: "LinkedIn", instagram: "Instagram", facebook: "Facebook", x: "X" };
let settings = { limits: {}, accounts: [] };
let thread = sessionStorage.thread ||= crypto.randomUUID();
const dirty = new Set(); // posts and replies with unsaved typing are not redrawn

/* Build elements from text only. Emails and AI output are never treated as HTML. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(child => child !== null && child !== undefined && child !== false));
  return node;
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(Array.isArray(detail) ? detail.map(item => item.msg).join(" ") : detail || "The server had a problem.");
  }
  return data;
}

function say(message, error = true) {
  $("notices").hidden = false;
  $("notices").replaceChildren(el("ul", {}, el("li", { className: error ? "error" : "", textContent: message })),
    el("button", { textContent: "Close", onclick: () => { $("notices").hidden = true; } }));
}

/* A button that is disabled while its work runs and shows any error. */
function action(label, work, main = false) {
  const button = el("button", { type: "button", textContent: label, className: main ? "main" : "" });
  button.onclick = () => busy(button, work);
  return button;
}
async function busy(button, work) {
  button.disabled = true;
  try { await work(); } catch (error) { say(error.message); } finally { button.disabled = false; }
}

const when = text => new Date(text).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const none = text => el("p", { className: "meta", textContent: text });

/* Posts */
const accountName = post => settings.accounts.find(account => account.id === post.account_id)?.name;
function postCard(post) {
  const open = ["draft", "approved", "failed"].includes(post.status);
  const text = el("textarea", { value: post.content, rows: 9, readOnly: !open, ariaLabel: `Text of post ${post.id}` });
  const image = post.image && el("img", { src: `/media/${post.image}`, alt: `Image for post ${post.id}`, loading: "lazy" });
  const key = `post-${post.id}`, path = `/posts/${post.id}`;
  const done = async () => { dirty.delete(key); await showPosts(); };
  const save = async () => { if (text.value !== post.content) post = await api(path, "PUT", { text: text.value }); };
  text.oninput = () => dirty.add(key);
  const card = el("article", { className: "card" },
    el("p", { className: "meta" }, el("b", { textContent: PLATFORMS[post.platform] }),
      el("span", { textContent: post.status === "draft" ? "to review" : post.status }), el("span", { textContent: `#${post.id}` })),
    image, text,
    el("p", { className: "meta", textContent: `${post.content.length} of ${settings.limits[post.platform]} characters` }),
    !open && accountName(post) && none(`Account: ${accountName(post)}`),
    post.scheduled_at && open && none(`Scheduled: ${when(post.scheduled_at)}`),
    post.error && el("p", { className: "error", textContent: post.error }),
    post.url && el("a", { href: post.url, target: "_blank", rel: "noopener", textContent: "Open post" }));
  if (!open) return card;

  const name = accountName(post);
  const choice = el("select", { ariaLabel: `Account of post ${post.id}` },
    ...settings.accounts.filter(account => account.platform === post.platform).map(account => el("option", { value: account.id, textContent: account.name })),
    el("option", { value: "", textContent: "No account (simulate)" }));
  choice.value = post.account_id ?? "";
  choice.onchange = () => busy(choice, async () => { await save(); await api(path + "/account", "PUT", { account_id: Number(choice.value) || null }); await done(); });
  card.append(el("label", {}, "Post to ", choice));

  const time = el("input", { type: "datetime-local", ariaLabel: `Publishing time of post ${post.id}` });
  const request = el("input", { placeholder: "Make it shorter…", ariaLabel: `Rewrite post ${post.id}` });
  const buttons = el("div", { className: "row" });
  if (post.status !== "approved") buttons.append(action(name ? `Approve for ${name}` : "Approve", async () => { await save(); await api(path + "/approve", "POST", { text: text.value, account_id: post.account_id }); await done(); }, true));
  else buttons.append(action("Publish now", async () => {
    if (text.value !== post.content) throw new Error("Save and approve your changes first.");
    if (name && !confirm(`Publish post ${post.id} on ${PLATFORMS[post.platform]} as ${name} now?`)) return;
    await api(path + "/publish", "POST"); await done(); }, true));
  buttons.append(action("Save", async () => { await save(); await done(); }),
    action(post.image ? "New image" : "Add image", async () => { await save(); await api(path + "/image", "POST"); await done(); }),
    post.image ? action("Remove image", async () => { await save(); await api(path + "/image", "DELETE"); await done(); }) : "",
    action("Discard", async () => { if (confirm(`Discard post ${post.id}?`)) { await api(path, "DELETE"); await done(); } }));
  card.append(buttons);
  if (post.status !== "failed") card.append(el("div", { className: "row" }, time,
    action("Set time", async () => { if (!time.value) throw new Error("Choose a date and time."); await save(); await api(path + "/schedule", "POST", { when: new Date(time.value).toISOString() }); await done(); }),
    post.scheduled_at ? action("Clear time", async () => { await save(); await api(path + "/schedule", "POST", { when: null }); await done(); }) : ""));
  card.append(el("div", { className: "row" }, request, action("Rewrite", async () => {
    if (!request.value.trim()) throw new Error("Say what to change.");
    await save(); await api(path + "/rewrite", "POST", { text: request.value }); await done(); })));
  return card;
}
async function showPosts() {
  settings = await api("/status");
  const wanted = $("filter").value;
  const found = (await api("/posts")).filter(post => !wanted || post.status === wanted || (wanted === "done" && ["published", "simulated"].includes(post.status)));
  $("post-list").replaceChildren(...(found.length ? found.map(postCard) : [none("No posts here. Ask the assistant to write one.")]));
}

/* Inbox */
function mailItem(mail) {
  const key = `mail-${mail.id}`, path = `/emails/${encodeURIComponent(mail.id)}`;
  const extra = el("div");
  const showReply = reply => {
    const text = el("textarea", { value: reply.body, rows: 8, ariaLabel: `Reply to ${mail.subject}`, oninput: () => dirty.add(key) });
    if (!["draft", "failed"].includes(reply.status)) return extra.replaceChildren(none(`Reply ${reply.status}`), el("pre", { textContent: reply.body }));
    extra.replaceChildren(reply.error ? el("p", { className: "error", textContent: reply.error }) : "", text,
      action("Send reply", async () => {
        if (/\[[^\]]+\]/.test(text.value) && !confirm("The reply still has [brackets]. Send anyway?")) return;
        if (settings.email_mode === "gmail" && !confirm(`Send this reply to ${mail.sender}?`)) return;
        showReply(await api(`/replies/${reply.id}/send`, "POST", { text: text.value })); dirty.delete(key); }, true));
  };
  if (mail.reply) showReply(mail.reply);
  return el("article", { className: "item" },
    el("p", { className: "meta" }, el("b", { textContent: mail.sender }), el("span", { textContent: when(mail.received_at) })),
    el("p", {}, el("b", { textContent: mail.subject + " " }), el("span", { className: "tag" + (mail.important ? " hot" : ""), textContent: mail.category }),
      mail.kind !== "none" ? el("span", { className: "tag", textContent: mail.kind }) : "",
      mail.unread ? el("span", { className: "tag", textContent: "unread" }) : ""),
    el("p", { textContent: mail.summary }),
    mail.actions.length ? el("p", { textContent: "To do: " + mail.actions.join("; ") }) : null,
    mail.deadline && el("p", { textContent: "Deadline: " + mail.deadline }),
    el("details", {}, el("summary", { textContent: "Full email" }), el("pre", { textContent: mail.body })),
    extra,
    el("div", { className: "row" },
      action("Draft reply", async () => showReply(await api(path + "/reply", "POST", { text: "" }))),
      action("Summarize conversation", async () => {
        const result = await api(path + "/summary", "POST");
        say([result.summary, ...result.actions, ...result.dates].join("\n"), false); }),
      mail.done ? none("Done") : action("Mark done", async () => { await api(path + "/done", "POST"); dirty.delete(key); await showInbox(); })));
}
async function showInbox() {
  const wanted = $("mail-filter").value;
  const found = (await api("/emails")).filter(mail => !wanted || mail.category === wanted || (wanted === "important" && mail.important) || (wanted === "reply" && mail.needs_reply && !mail.done));
  $("mail-list").replaceChildren(...(found.length ? found.map(mailItem) : [none("No emails here. Press Check now.")]));
}
$("check").onclick = event => busy(event.target, async () => { const result = await api("/emails/check", "POST"); await showInbox(); say(`${result.new} new emails.`, false); });
$("brief").onclick = event => busy(event.target, async () => { const { text } = await api("/emails/briefing", "POST"); $("briefing").textContent = text; $("briefing").hidden = false; await showInbox(); });

/* Schedule */
$("days").append(...DAYS.map(day => el("label", { className: "tick" }, el("input", { type: "checkbox", value: day }), day)));
$("platforms").append(...Object.entries(PLATFORMS).map(([id, name]) => el("label", { className: "tick" }, el("input", { type: "checkbox", value: id, checked: id === "linkedin" }), name)));
const checked = id => [...$(id).querySelectorAll("input:checked")].map(box => box.value);
$("kind").onchange = $("frequency").onchange = () => {
  $("topic-field").hidden = $("platform-field").hidden = $("kind").value !== "create_posts";
  $("time-field").hidden = $("frequency").value === "hourly";
  $("hours-field").hidden = $("frequency").value !== "hourly";
  $("days-field").hidden = $("frequency").value !== "weekly";
};
$("job").onsubmit = event => {
  event.preventDefault();
  busy(event.submitter, async () => {
    await api("/jobs", "POST", { kind: $("kind").value, request: $("topic").value, platforms: checked("platforms"), research: $("use-research").checked,
      schedule: { frequency: $("frequency").value, time: $("time").value, days: checked("days"), every_hours: Number($("hours").value) } });
    $("topic").value = ""; await showSchedule(); });
};
async function showSchedule() {
  const [jobs, posts] = await Promise.all([api("/jobs"), api("/posts")]);
  const planned = posts.filter(post => post.scheduled_at && ["draft", "approved"].includes(post.status)).sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
  $("job-list").replaceChildren(...(jobs.length ? jobs.map(job => el("article", { className: "item" }, el("p", {}, el("b", { textContent: job.title })),
    el("p", { textContent: `${job.repeats}. Next: ${when(job.next_run_at)}${job.last_status ? `. Last run: ${job.last_status}` : ""}` }),
    action("Remove", async () => { await api(`/jobs/${job.id}`, "DELETE"); await showSchedule(); }))) : [none("No recurring tasks.")]));
  $("planned").replaceChildren(...(planned.length ? planned.map(post => el("article", { className: "item" },
    el("p", {}, el("b", { textContent: `${when(post.scheduled_at)}, ${PLATFORMS[post.platform]}, ${accountName(post) || "simulated"}` }), post.status === "draft" ? " (not approved yet)" : ""),
    el("p", { textContent: post.content.slice(0, 140) }))) : [none("No scheduled posts.")]));
}

/* Accounts */
const HELP = {
  linkedin: "Create an app at linkedin.com/developers, add 'Share on LinkedIn' and 'Sign In with LinkedIn using OpenID Connect', then create a token with openid, profile and w_member_social. It lasts about 60 days.",
  facebook: "Use a Page token with pages_manage_posts and pages_read_engagement from your app at developers.facebook.com. Personal profiles cannot be used.",
  instagram: "Needs a professional account linked to a Facebook Page, and a Page token with instagram_basic and instagram_content_publish. Instagram downloads images itself, so host the var/media folder at a public address.",
  x: "Create an app at console.x.com, give it read and write access, then create all four keys. X may charge for API use." };
let fields = {};
$("account-platform").append(...Object.entries(PLATFORMS).map(([id, name]) => el("option", { value: id, textContent: name })));
function showFields() {
  const platform = $("account-platform").value;
  $("account-help").textContent = HELP[platform];
  $("account-fields").replaceChildren(...(fields[platform] || []).map(field => el("label", { className: "wide" }, field.label,
    el("input", { name: field.name, required: field.required, type: /token|key|secret/.test(field.name) ? "password" : "text", autocomplete: "off" }))));
}
$("account-platform").onchange = showFields;
$("connect").onsubmit = event => {
  event.preventDefault();
  busy(event.submitter, async () => {
    const keys = Object.fromEntries([...$("account-fields").querySelectorAll("input")].map(input => [input.name, input.value]));
    const account = await api("/accounts", "POST", { platform: $("account-platform").value, keys });
    showFields(); await showAccounts(); say(`${account.name} is connected.`, false); });
};
async function showAccounts() {
  settings = await api("/status");
  if (!Object.keys(fields).length) { fields = await api("/accounts/fields"); showFields(); }
  $("account-list").replaceChildren(...(settings.accounts.length ? settings.accounts.map(account => el("div", { className: "item row" },
    el("b", { textContent: account.name }), el("span", { className: "tag", textContent: PLATFORMS[account.platform] }),
    action("Remove", async () => { if (confirm(`Remove ${account.name}? Its waiting posts go back to review.`)) { await api(`/accounts/${account.id}`, "DELETE"); await showAccounts(); } }))) : [none("No accounts yet.")]));
}

/* Activity */
async function showActivity() {
  const [history, memory] = await Promise.all([api("/history"), api("/preferences")]);
  $("history").replaceChildren(...(history.length ? history.map(entry => el("details", { className: "item" },
    el("summary", {}, el("b", { textContent: entry.request }), ` ${when(entry.started_at)} `, el("span", { className: "tag" + (entry.status === "failed" ? " error" : ""), textContent: entry.status })),
    el("pre", { textContent: entry.result }))) : [none("Nothing has run yet.")]));
  $("memory").replaceChildren(...(memory.length ? memory.map(item => el("div", { className: "item row" }, el("span", { textContent: item.text }),
    action("Forget", async () => { await api(`/preferences/${item.id}`, "DELETE"); await showActivity(); }))) : [none("Tell the assistant, for example: remember that I prefer short posts.")]));
}

/* Assistant */
$("chat").onsubmit = event => {
  event.preventDefault();
  const message = $("message").value.trim();
  if (!message) return;
  $("starters").hidden = true;
  const answer = el("div", { className: "turn", textContent: "Working…" });
  $("log").append(el("div", { className: "turn you", textContent: message }), answer);
  $("message").value = "";
  answer.scrollIntoView({ block: "end" });
  busy($("chat").querySelector(".main"), async () => {
    try { answer.textContent = (await api("/chat", "POST", { message, thread_id: thread })).reply; }
    catch (error) { answer.textContent = error.message; answer.classList.add("error"); }
  });
};
$("message").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!$("chat").querySelector(".main").disabled) $("chat").requestSubmit(); }
};
$("starters").querySelectorAll("button").forEach(button => { button.onclick = () => { $("message").value = button.textContent; $("message").focus(); }; });
$("fresh").onclick = () => { thread = sessionStorage.thread = crypto.randomUUID(); $("log").replaceChildren($("starters")); $("starters").hidden = false; };

/* Navigation and refresh */
const VIEWS = { assistant: () => {}, posts: showPosts, inbox: showInbox, schedule: showSchedule, accounts: showAccounts, activity: showActivity };
const current = () => VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : "assistant";
function open() {
  for (const name in VIEWS) $(name).hidden = name !== current();
  document.querySelectorAll("nav button").forEach(button => button.dataset.view === current() ? button.setAttribute("aria-current", "page") : button.removeAttribute("aria-current"));
  dirty.clear();
  Promise.resolve(VIEWS[current()]()).catch(error => say(error.message));
}
document.querySelectorAll("nav button").forEach(button => { button.onclick = () => { location.hash = button.dataset.view; }; });
window.onhashchange = open;
$("filter").onchange = $("mail-filter").onchange = open;

let shown = "";
async function refresh() {
  try {
    settings = await api("/status");
    $("modes").textContent = `${settings.accounts.length ? `Accounts connected: ${settings.accounts.length}` : "No account: publishing is simulated"} · ${settings.email_mode === "demo" ? "Sample inbox" : "Gmail"} · ${settings.llm}`;
    const ids = settings.notifications.map(item => item.id).join();
    if (ids && ids !== shown) {
      $("notices").hidden = false;
      $("notices").replaceChildren(el("ul", {}, ...settings.notifications.map(item => el("li", { className: item.level === "error" ? "error" : "", textContent: item.message }))),
        action("Clear", async () => { await api("/notifications/read", "POST"); $("notices").hidden = true; }));
      if (shown !== "" && !dirty.size && !document.activeElement?.matches("input, textarea, select")) open();
    }
    shown = ids;
  } catch { $("modes").textContent = "The server is not reachable"; }
}
refresh().then(open);
setInterval(refresh, 15000);
