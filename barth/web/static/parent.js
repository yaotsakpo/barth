const $ = (id) => document.getElementById(id);
const LABELS = {
  "simple.wikipedia.org": ["Simple English Wikipedia", "Written in simpler words. A good start for children."],
  "en.wikipedia.org": ["English Wikipedia", "Much more detail, written for adults."],
};
let topics = [], state = null;

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await r.json();
  if (r.status === 401) { showLogin(); throw new Error(""); }
  if (!r.ok) throw new Error(data.error || "something went wrong");
  return data;
}

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  for (const k of kids) e.append(k);
  return e;
}

function ago(t) {
  const m = Math.floor((Date.now() / 1000 - t) / 60);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : `${Math.floor(m / 1440)} days ago`;
}

function showLogin() {
  $("app").classList.add("hidden");
  $("login").classList.remove("hidden");
  $("pinInput").focus();
}

function renderTags() {
  const box = $("tags");
  box.querySelectorAll(".tag").forEach((t) => t.remove());
  for (const t of topics) {
    const x = el("button", { type: "button", textContent: "×", title: `Remove ${t}` });
    x.onclick = () => { topics = topics.filter((y) => y !== t); renderTags(); };
    box.insertBefore(el("span", { className: "tag" }, t, x), $("tagInput"));
  }
}

function render(s) {
  state = s;
  if (document.activeElement?.id !== "langInput") $("langInput").value = (s.languages || []).join(", ");
  $("title").textContent = s.name;
  document.querySelectorAll(".nm").forEach((n) => { n.textContent = s.name; });
  document.title = `${s.name} · Parent`;

  // requests
  const req = $("requests");
  req.replaceChildren();
  $("requestsCard").classList.toggle("alert", s.requests.length > 0);
  if (!s.requests.length) req.append(el("p", { className: "muted", textContent: "No requests right now." }));
  for (const r of s.requests) {
    const actions = el("div", { className: "actions" });
    for (const [action, label, cls] of [["once", "Allow once", "btn primary"], ["always", "Always allow", "btn"], ["decline", "Not now", "btn no"]]) {
      const b = el("button", { className: cls, textContent: label });
      b.onclick = async () => {
        b.disabled = true;
        try { render(await api("/api/parent/request", { topic: r.topic, action })); } catch (e) { alert(e.message); b.disabled = false; }
      };
      actions.append(b);
    }
    req.append(el("div", { className: "request" },
      el("div", { className: "q", textContent: `May ${s.name} learn about ${r.word}?` }),
      el("div", { className: "said", textContent: `Your child asked ${r.asks} times, ${ago(r.opened)}: ${r.examples.map((x) => `“${x}”`).join(" · ")}` }),
      actions));
  }
  const answered = s.answered.slice(-3).reverse().map((r) => `${r.word} (${r.status === "granted" ? "allowed" : "not now"})`);
  if (answered.length) req.append(el("p", { className: "answered", textContent: `Answered lately: ${answered.join(", ")}` }));

  // policy
  const src = $("sources");
  src.replaceChildren();
  const chosen = s.policy ? s.policy.sources : [];
  for (const name of s.sources) {
    const [title, hint] = LABELS[name] || [name, ""];
    src.append(el("label", { className: "check" },
      el("input", { type: "checkbox", value: name, checked: chosen.includes(name) }),
      el("span", {}, `${title} `, el("small", { textContent: `${name}. ${hint}` }))));
  }
  topics = s.policy ? [...s.policy.topics] : [];
  $("anyTopic").checked = !!(s.policy && s.policy.any_topic);
  $("anyWarn").hidden = !$("anyTopic").checked;
  renderTags();
  const dur = $("duration");
  if (!dur.options.length) for (const d of s.durations) dur.append(el("option", { value: d, textContent: d }));
  dur.value = "30 days";
  $("signed").textContent = s.statement
    ? `Signed policy: "${s.statement}" · valid until ${new Date(s.expires).toLocaleString()}` +
      (s.policy && s.policy.any_topic ? " · Any topic: Barth may learn about anything your child brings up." : "")
    : `No valid policy${s.invalid ? ` (${s.invalid})` : ""}: Barth may not learn anything yet.`;

  // learned
  const learned = $("learned");
  learned.replaceChildren();
  if (!s.learned.length) learned.append(el("tr", {}, el("td", { className: "muted", textContent: "Nothing yet." })));
  for (const l of s.learned) {
    learned.append(el("tr", {}, el("td", { className: "when", textContent: ago(l.t) }),
      el("td", { textContent: l.topic }), el("td", { className: "muted", textContent: `from ${l.source}` })));
  }

  // decisions
  const dec = $("decisions");
  dec.replaceChildren();
  if (!s.decisions.length) dec.append(el("tr", {}, el("td", { className: "muted", textContent: "No decisions yet." })));
  for (const d of s.decisions) {
    const verdict = d.allowed ? el("span", { className: "pill yes", textContent: "allowed" }) : el("span", { className: "pill held", textContent: "held" });
    const why = d.allowed ? (d.approved_once ? "your one-time approval" : "named in your policy") : `not named: ${d.missing.join(", ")}`;
    dec.append(el("tr", {}, el("td", { className: "when", textContent: new Date(d.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }),
      el("td", {}, verdict), el("td", { textContent: `${d.topic} from ${d.source}` }), el("td", { className: "muted", textContent: why })));
  }
}

$("tagInput").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" && e.key !== ",") return;
  e.preventDefault();
  const t = e.target.value.trim().toLowerCase();
  if (t && !topics.includes(t)) { topics.push(t); renderTags(); }
  e.target.value = "";
});

$("anyTopic").addEventListener("change", () => { $("anyWarn").hidden = !$("anyTopic").checked; });

$("policyForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const anyTopic = $("anyTopic").checked;
  if (anyTopic && !confirm($("anyWarn").textContent + "\n\nAllow any topic anyway?")) return;
  $("policyErr").textContent = $("policyOk").textContent = "";
  const pending = $("tagInput").value.trim().toLowerCase();
  if (pending && !topics.includes(pending)) topics.push(pending);
  $("tagInput").value = "";
  $("save").disabled = true;
  try {
    render(await api("/api/parent/policy", {
      sources: [...document.querySelectorAll("#sources input:checked")].map((i) => i.value),
      topics, any_topic: anyTopic, confirm_any_topic: anyTopic, duration: $("duration").value,
    }));
    $("policyOk").textContent = "Signed by inbin-gate. Barth follows it from now on.";
  } catch (err) {
    $("policyErr").textContent = err.message;
  } finally {
    $("save").disabled = false;
  }
});

$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("loginErr").textContent = "";
  try {
    await api("/api/parent/login", { pin: $("pinInput").value });
    $("pinInput").value = "";
    await load();
  } catch (err) {
    $("loginErr").textContent = err.message;
  }
});

$("logout").addEventListener("click", async () => {
  await api("/api/parent/logout", {});
  showLogin();
});

$("langForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("langErr").textContent = "";
  const languages = $("langInput").value.split(",").map((l) => l.trim()).filter(Boolean);
  try { render(await api("/api/parent/languages", { languages })); } catch (e) { $("langErr").textContent = e.message; }
});

async function load() {
  const s = await api("/api/parent/state");
  $("login").classList.add("hidden");
  $("app").classList.remove("hidden");
  render(s);
}

api("/api/hello").then((h) => {
  document.querySelectorAll(".nm").forEach((n) => { n.textContent = h.name; });
  if (h.sandbox) {
    $("sandbox").classList.remove("hidden");
    $("pinHint").textContent = `Demo PIN: ${h.pin}`;
    $("pinHint").classList.remove("hidden");
  }
  return load();
}).catch(() => {});

// keep requests fresh while the screen is open
setInterval(() => { if (!$("app").classList.contains("hidden") && document.activeElement?.id !== "tagInput") api("/api/parent/state").then((s) => { if (JSON.stringify(s.requests) !== JSON.stringify(state?.requests) || s.learned.length !== state?.learned.length) render(s); }).catch(() => {}); }, 5000);
