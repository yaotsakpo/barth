const $ = (id) => document.getElementById(id);
const chat = $("chat"), text = $("text"), mic = $("mic"), speakBtn = $("speak");
let name = "Barth", newsSeen = 0, busy = true;  // until the server says hello
let speakOn = localStorage.getItem("barth-speak") !== "off";
speakBtn.setAttribute("aria-pressed", String(speakOn));

function add(kind, body, extra) {
  $("empty")?.remove();
  const el = document.createElement("div");
  el.className = kind;
  el.textContent = body;
  if (extra) {
    const s = document.createElement("span");
    s.className = "src";
    s.textContent = extra;
    el.appendChild(s);
  }
  chat.appendChild(el);
  chat.scrollTop = chat.scrollHeight;
  return el;
}

function say(words) {
  if (!speakOn || !("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(words);
  u.rate = 0.95;
  speechSynthesis.speak(u);
}

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || "something went wrong");
  return data;
}

async function send(message) {
  message = message.trim();
  if (!message || busy) return;
  busy = true;
  add("msg kid", message);
  const dots = add("typing", `${name} is thinking…`);
  try {
    const r = await api("/api/talk", { message });
    dots.remove();
    let extra = "";
    if (r.sources.length) extra = `from what ${name} learned: ${r.sources.join(", ")}`;
    if (r.asked_parent) extra = `${name} asked your parent`;
    add(r.asked_parent ? "msg barth asked" : "msg barth", r.reply, extra);
    say(r.reply);
  } catch (e) {
    dots.remove();
    add("note", e.message);
  } finally {
    busy = false;
  }
}

$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy) return;  // keep what the child typed until Barth is ready
  send(text.value);
  text.value = "";
});
document.querySelectorAll(".chip").forEach((c) => c.addEventListener("click", () => send(c.textContent.toLowerCase())));
speakBtn.addEventListener("click", () => {
  speakOn = !speakOn;
  localStorage.setItem("barth-speak", speakOn ? "on" : "off");
  speakBtn.setAttribute("aria-pressed", String(speakOn));
  if (!speakOn && "speechSynthesis" in window) speechSynthesis.cancel();
});

// talking instead of typing: the browser turns speech into text
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!Recognition) {
  mic.classList.add("hidden");
  text.placeholder = "Type here";
} else {
  const rec = new Recognition();
  rec.lang = "en-US";
  rec.interimResults = false;
  rec.onresult = (e) => send(e.results[0][0].transcript);
  rec.onend = () => mic.classList.remove("listening");
  rec.onerror = () => mic.classList.remove("listening");
  mic.addEventListener("click", () => {
    if (mic.classList.contains("listening")) return rec.stop();
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    mic.classList.add("listening");
    rec.start();
  });
}

// what Barth learned by itself, shown as it happens
async function poll() {
  try {
    const r = await api(`/api/news?since=${newsSeen}`);
    for (const e of r.events) {
      newsSeen = Math.max(newsSeen, e.n);
      if (e.kind === "learned") add("note", `${name} just learned about ${e.topic} (from ${e.source})`);
    }
  } catch (_) { /* try again next time */ }
  setTimeout(poll, 3000);
}

api("/api/hello").then((h) => {
  busy = false;
  name = h.name;
  $("name").textContent = name;
  document.title = name;
  if (h.sandbox) {
    $("sandbox").classList.remove("hidden");
    $("pin").textContent = h.pin;
  }
  poll();
}).catch((e) => add("note", e.message));
