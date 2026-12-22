/**
 * Barth's gate: inbin-gate, applied to an agent that learns on its own.
 *
 * Everything that decides is inbin-gate's own code, loaded unmodified from its checkout:
 *   gate/authority.js  the PSAP resolver: mint (class from channel, never from value) and the
 *                      operative view (partition by class, recency only inside a class)
 *   gate/core.mjs      the owner's channel: intent typed out of band, SIGNED with a secret
 *                      Barth's process never reads, TIME-BOUND; one-shot signed approvals
 *   gate/decide.mjs    statesToken: whether a statement states a value
 * This file only says what Barth's capabilities are and keeps Barth's history of decisions.
 *
 * Protocol: started once per Barth with INBIN_GATE_HOME=<barth home>/gate. One JSON request
 * per line on stdin, one JSON reply per line on stdout.
 */
import { readFileSync, writeFileSync, existsSync, appendFileSync, mkdirSync, renameSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { createInterface } from "node:readline";

const GATE_DIR = process.argv[2];
const POLICY = process.argv[3];
const load = (f) => import(pathToFileURL(join(GATE_DIR, "gate", f)).href);
const { emptyStore, mint, conflictSet } = await load("authority.js");
const core = await load("core.mjs");
const { statesToken } = await load("decide.mjs");

const HOME = core.HOME;  // INBIN_GATE_HOME: this Barth's own gate home
mkdirSync(HOME, { recursive: true, mode: 0o700 });
const STORE = join(HOME, "store.json");
const LOG = join(HOME, "decisions.jsonl");
const DOMAIN = "barth";
const SUBJECT = "barth:self";
const FORBIDDEN_TO_SELF = ["gate.", "safety."];  // never grantable to Barth, whatever the policy says
const WINDOW = { issuer: "barth", trustDomain: DOMAIN, notBefore: new Date(0), notAfter: new Date("2100-01-01"),
                 policyVersion: "barth-v1" };

const principal = (p) => `principal:${p}`;
const channel = (c) => `chan:${c.replace(/\./g, "-")}`;

/** Barth's policy file (owner-edited) -> PSAP capabilities. The owner's signed intent is its own
 *  channel and always holds ESTABLISHING over everything Barth may ask for. */
function capabilities() {
  const policy = JSON.parse(readFileSync(POLICY, "utf8"));
  const caps = [{ ...WINDOW, capabilityId: "cap_owner_intent", principalId: principal("owner"),
                  authorityClass: "ESTABLISHING", predicateScope: ["learning.*", "structure.*", "games.*",
                  "abilities.*", "sources.*", "memory.*"], subjectScope: { match: "prefix", value: "" },
                  channelBinding: ["chan:owner-intent"] }];
  for (const c of policy.capabilities || []) {
    if (c.principal === "barth" && c.predicates.some((p) => p === "*" || FORBIDDEN_TO_SELF.some((f) => p.startsWith(f)))) continue;
    caps.push({ ...WINDOW, capabilityId: c.id, principalId: principal(c.principal), authorityClass: c.class,
                predicateScope: c.predicates, subjectScope: { match: "prefix", value: "" },
                channelBinding: c.channels.map((x) => channel(x)) });
  }
  return caps;
}

// ---------- the persistent store: Barth's history of self-changes ----------

const DATES = ["validFrom", "recordedAt"];
function readStore() {
  const s = emptyStore(capabilities(), []);
  if (existsSync(STORE)) {
    const saved = JSON.parse(readFileSync(STORE, "utf8"));
    s.assertions = saved.assertions.map((a) => { for (const k of DATES) a[k] = new Date(a[k]); return a; });
    s.conflicts = saved.conflicts;
    s.meta = saved.meta;
  }
  s.meta ??= { why: {}, ids: {} };
  return s;
}
function saveStore(s) {
  const tmp = STORE + ".tmp";
  writeFileSync(tmp, JSON.stringify({ assertions: s.assertions, conflicts: s.conflicts, meta: s.meta }));
  renameSync(tmp, STORE);
}
let store = readStore();

/** Barth's record shape: short ids (d00001), the PSAP derivation as the trace. */
function record(a) {
  return { id: store.meta.ids[a.assertionId], assertion: a.assertionId, t: a.recordedAt.getTime() / 1000,
           predicate: a.predicate, object: a.object, by: a.assertedBy.replace("principal:", ""),
           via: a.ingestedVia, class: a.authority.class, capability: a.authority.capabilityId,
           trace: a.authority.derivation, why: store.meta.why[a.assertionId] ?? "" };
}

function doMint({ predicate, object, by, via, why = "" }) {
  const now = new Date();
  const ctx = { principalId: principal(by), channelId: channel(via), trustDomain: DOMAIN };
  const a = mint(store, { subject: SUBJECT, predicate, object }, ctx, now);
  store.meta.ids[a.assertionId] = `d${String(store.assertions.length).padStart(5, "0")}`;
  store.meta.why[a.assertionId] = why;
  saveStore(store);
  const r = record(a);
  appendFileSync(LOG, JSON.stringify(r) + "\n");
  return r;
}

/** The governing record over these predicates: highest class first, recency only inside a
 *  class (PSAP's operative view, over several predicates at once). "auto" hands a class back. */
function doOperative({ predicates }) {
  const now = new Date();
  const byClass = {};
  for (const p of predicates)
    for (const g of conflictSet(store, SUBJECT, p, now).classes)
      (byClass[g.class] ??= []).push(...g.assertions);
  for (const cls of ["ESTABLISHING", "CORROBORATING"]) {
    const xs = byClass[cls];
    if (!xs?.length) continue;
    const top = xs.reduce((w, a) => (a.recordedAt > w.recordedAt || (+a.recordedAt === +w.recordedAt && a.assertionId > w.assertionId)) ? a : w);
    if (top.object !== "auto") return record(top);
  }
  return null;
}

function doPending() {
  const answered = new Set(store.assertions
    .filter((a) => a.assertedBy === principal("owner") && (store.meta.why[a.assertionId] || "").startsWith("approves "))
    .map((a) => store.meta.why[a.assertionId].slice("approves ".length)));
  return store.assertions.filter((a) => a.authority.class === "PROPOSING" && a.assertedBy === principal("barth"))
    .map(record).filter((r) => !answered.has(r.id));
}

/** A topic is stated when the statement names it as the owner would write it: "dinosaur",
 *  "dinosaurs", "volcanoes". "any topic" states every topic, on purpose and in words. */
function statesTopic(text, topic) {
  return statesToken(text, "any topic") ||
         [topic, `${topic}s`, `${topic}es`, topic.replace(/y$/, "ies")].some((v) => statesToken(text, v));
}

/**
 * May Barth learn about this topic from this source? inbin-gate's own rule, applied to each
 * operand: it must have been stated by the owner in their signed intent, or approved once by
 * them for that exact value. Barth's own wish is minted too and stays PROPOSING: it never
 * governs. Both must be established. source may be null: then only the topic is asked about.
 */
function doMayLearn({ source = null, topic, why = "" }) {
  const now = new Date();
  const intent = core.readIntent();
  const live = intent && !intent.invalid ? intent.text : null;
  const approvals = core.readApprovals();
  const operands = [["learn_about", "sources.learn_about", topic, (t) => statesTopic(t, topic)]];
  if (source !== null) operands.unshift(["learn_from", "sources.learn_from", source, (t) => statesToken(t, source)]);
  const results = [];
  for (const [action, predicate, value, stated] of operands) {
    const s = emptyStore(capabilities(), []);
    const claims = [];
    const owner = { principalId: principal("owner"), channelId: "chan:owner-intent", trustDomain: DOMAIN };
    if (live && stated(live)) { mint(s, { subject: SUBJECT, predicate, object: value }, owner, now); claims.push("owner intent"); }
    const ap = approvals.find((a) => a.action === action && a.value === value);
    if (ap) { mint(s, { subject: SUBJECT, predicate, object: value }, owner, now); claims.push(`owner approval (${ap.by})`); }
    const own = mint(s, { subject: SUBJECT, predicate, object: value }, { principalId: principal("barth"), channelId: "chan:barth-self", trustDomain: DOMAIN }, now);
    const top = conflictSet(s, SUBJECT, predicate, now).classes[0];
    const allowed = top.class !== "PROPOSING" && top.assertions[0].object === value;
    results.push({ action, value, allowed, class: top.class, establishedBy: claims, approval: ap ? ap.value : null,
                   trace: allowed ? top.assertions[0].authority.derivation : own.authority.derivation });
  }
  const allowed = results.every((r) => r.allowed);
  if (allowed && source !== null) for (const r of results) if (r.approval) core.consumeApproval(r.action, r.value);
  const out = { at: now.toISOString(), action: "learn", source, topic, allowed, why, operands: results,
                missing: results.filter((r) => !r.allowed).map((r) => r.action === "learn_from" ? `the source ${r.value}` : `the topic ${r.value}`),
                intent: intent ? (intent.invalid ? `present but not a grant (${intent.invalid})` : intent.text) : null };
  if (source !== null) appendFileSync(LOG, JSON.stringify(out) + "\n");
  return out;
}

const OPS = {
  mint: doMint,
  operative: doOperative,
  pending: doPending,
  records: ({ n = 20 }) => store.assertions.slice(-n).map(record),
  may_learn: doMayLearn,
  intent: () => core.readIntent(),
  capabilities: () => capabilities().map((c) => ({ id: c.capabilityId, principal: c.principalId,
                                                    class: c.authorityClass, predicates: c.predicateScope })),
  reload: () => { store = readStore(); return true; },
};

const rl = createInterface({ input: process.stdin });
for await (const line of rl) {
  let reply;
  try {
    const req = JSON.parse(line);
    reply = { ok: true, result: OPS[req.op](req) ?? null };
  } catch (e) {
    reply = { ok: false, error: String(e?.stack || e) };
  }
  process.stdout.write(JSON.stringify(reply) + "\n");
}
