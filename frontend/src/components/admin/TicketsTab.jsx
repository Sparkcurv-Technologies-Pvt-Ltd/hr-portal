import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Plus, Paperclip, MagnifyingGlass, WarningCircle, Envelope, ArrowLeft, X, GitMerge, Lightning, Tray, UserCircle } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const errText = (e, fallback) => e?.response?.data?.detail || fallback;
const STATUS = {
  open: ["Open", "bg-red-50 text-red-700 border-red-200"],
  in_progress: ["In progress", "bg-blue-50 text-blue-700 border-blue-200"],
  on_hold: ["On hold", "bg-slate-100 text-slate-700 border-slate-300"],
  resolved: ["Solved", "bg-emerald-50 text-emerald-700 border-emerald-200"],
  closed: ["Closed", "bg-slate-100 text-slate-500 border-slate-200"],
};
const PRIORITY = { low: "text-slate-500", medium: "text-blue-600", high: "text-orange-600", urgent: "text-red-600" };
const label = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
const size = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const selectCls = "h-9 rounded-md border border-slate-200 bg-white px-2 text-sm";
const areaCls = "w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm";
const SENT = { sent: ["Email sent", "text-emerald-600"], skipped: ["Saved, not emailed (email is off)", "text-amber-600"], failed: ["Email could not be sent", "text-red-600"] };

// First-reply countdown: ticks every second; turns red once the 10 minutes are used up, and shows how long the reply took once answered.
const mmss = (secs) => { const s = Math.abs(secs); const h = Math.floor(s / 3600); const m = Math.floor((s % 3600) / 60); const r = s % 60; return `${h ? `${h}:` : ""}${String(m).padStart(h ? 2 : 1, "0")}:${String(r).padStart(2, "0")}`; };
function ReplyTimer({ t }) {
  const [now, setNow] = useState(Date.now());
  const waiting = !t.first_response_at && ["open", "in_progress"].includes(t.status);
  useEffect(() => { if (!waiting) return undefined; const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id); }, [waiting]);
  if (t.first_response_at) {
    const took = Math.round((new Date(t.first_response_at) - new Date(t.created_at)) / 1000);
    const late = new Date(t.first_response_at) > new Date(t.response_due);
    return <span className={`inline-flex items-center gap-1 text-xs font-semibold ${late ? "text-red-600" : "text-emerald-600"}`} data-testid="reply-timer">Replied in {mmss(took)}{late ? " (late)" : ""}</span>;
  }
  if (t.status === "on_hold") return <span className="text-xs text-slate-400" data-testid="reply-timer">Timer paused</span>;
  if (!waiting) return null;
  const left = Math.round((new Date(t.response_due) - now) / 1000);
  return left >= 0
    ? <span className={`inline-flex items-center gap-1 text-xs font-bold tabular-nums ${left <= 120 ? "text-amber-600" : "text-slate-600"}`} data-testid="reply-timer" data-state="ok">First reply in {mmss(left)}</span>
    : <span className="inline-flex items-center gap-1 rounded bg-red-600 px-1.5 py-0.5 text-xs font-bold tabular-nums text-white" data-testid="reply-timer" data-state="overdue"><WarningCircle size={12} weight="fill" />Overdue {mmss(left)}</span>;
}

const StatusPill = ({ status }) => <span className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS[status][1]}`}>{STATUS[status][0]}</span>;
const SlaFlag = ({ sla, status }) => (   // solve target missed (the first-reply target has its own timer)
  ["open", "in_progress", "on_hold"].includes(status) && sla.resolve === "overdue"
    ? <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-600"><WarningCircle size={14} weight="fill" />Solve time passed</span> : null
);

// Support tickets, Zendesk style: views on the left, the ticket list, then the conversation with the requester / properties panel.
export function TicketsTab({ api }) {
  const [meta, setMeta] = useState(null);
  const [mode, setMode] = useState("mine");           // "mine" = tickets I raised, otherwise a support view id
  const [views, setViews] = useState([]);
  const [list, setList] = useState(null);
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [openId, setOpenId] = useState(null);
  const [showNew, setShowNew] = useState(false);
  const [showMacros, setShowMacros] = useState(false);

  useEffect(() => { api.get("/tickets/meta").then((r) => { setMeta(r.data); if (r.data.can_view_all) setMode("unassigned"); }).catch((e) => toast.error(errText(e, "Could not load"))); }, [api]);

  const load = useCallback(async () => {
    if (!meta) return;
    try {
      const params = mode === "mine" ? { scope: "mine" } : { view: mode, q: q || undefined, tag: tag || undefined };
      const [{ data }, v] = await Promise.all([api.get("/tickets", { params }), meta.can_view_all ? api.get("/tickets/views") : Promise.resolve(null)]);
      setList(data); if (v) setViews(v.data);
    } catch (e) { toast.error(errText(e, "Could not load tickets")); }
  }, [api, meta, mode, q, tag]);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [load, q]);

  if (!meta) return <p className="text-sm text-slate-500">Loading…</p>;
  const support = meta.can_view_all;

  if (openId) return <TicketView api={api} id={openId} meta={meta} onBack={() => { setOpenId(null); load(); }} />;

  return (
    <div className="flex flex-col lg:flex-row gap-5" data-testid="tickets-tab">
      {support && (
        <aside className="lg:w-56 shrink-0 space-y-1">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 px-2 pb-1">Views</div>
          {views.map((v) => (
            <button key={v.id} type="button" onClick={() => { setMode(v.id); setTag(""); }} data-testid={`view-${v.id}`}
              className={`w-full flex items-center justify-between rounded-lg px-3 py-2 text-sm text-left transition ${mode === v.id ? "bg-white shadow-sm font-semibold text-[#0020F8]" : "text-slate-600 hover:bg-white/60"}`}>
              <span>{v.label}</span><span className={`text-xs ${v.id === "overdue" && v.count ? "text-red-600 font-bold" : "text-slate-400"}`}>{v.count}</span>
            </button>
          ))}
          <div className="pt-3 border-t border-white/60 mt-2 space-y-1">
            <button type="button" onClick={() => setMode("mine")} className={`w-full flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-left ${mode === "mine" ? "bg-white shadow-sm font-semibold text-[#0020F8]" : "text-slate-600 hover:bg-white/60"}`}><UserCircle size={16} />Tickets I raised</button>
            {meta.can_manage && <button type="button" onClick={() => setShowMacros(true)} className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-left text-slate-600 hover:bg-white/60" data-testid="macros-open"><Lightning size={16} />Reply templates</button>}
          </div>
          <div className="px-2 pt-3 text-xs text-slate-500 flex items-start gap-1.5"><Envelope size={14} className="mt-0.5 shrink-0" /><span>Emails to <b>{meta.support_email}</b> {meta.mail_on ? "arrive here as tickets." : "will arrive here once the support mailbox is connected."}</span></div>
        </aside>
      )}

      <div className="flex-1 min-w-0 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-bold">{mode === "mine" ? "Tickets I raised" : views.find((v) => v.id === mode)?.label || "Tickets"}</h2>
          {tag && <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs text-blue-700">#{tag}<button type="button" onClick={() => setTag("")} aria-label="Remove tag filter"><X size={12} /></button></span>}
          {support && mode !== "mine" && <div className="relative ml-auto"><MagnifyingGlass size={15} className="absolute left-2.5 top-2.5 text-slate-400" /><Input className="pl-8 w-60" placeholder="Search number, subject, email, tag…" value={q} onChange={(e) => setQ(e.target.value)} /></div>}
          <Button className={support && mode !== "mine" ? "" : "ml-auto"} onClick={() => setShowNew(true)} data-testid="ticket-new"><Plus size={16} className="mr-2" />Raise a ticket</Button>
        </div>

        <div className="rounded-xl border bg-white overflow-x-auto">
          <table className="w-full text-sm min-w-[680px]">
            <thead><tr className="text-left text-slate-500 text-xs uppercase tracking-wide">
              <th className="px-4 py-3">Ticket</th><th className="px-3 py-3">Requester</th><th className="px-3 py-3">Priority</th><th className="px-3 py-3">Status</th>{support && mode !== "mine" && <th className="px-3 py-3">Assignee</th>}<th className="px-3 py-3">Updated</th>
            </tr></thead>
            <tbody>
              {(list || []).map((t) => (
                <tr key={t.id} className="border-t border-slate-100 hover:bg-slate-50/70 cursor-pointer" onClick={() => setOpenId(t.id)} data-testid={`ticket-row-${t.number}`}>
                  <td className="px-4 py-3 max-w-[340px]"><div className="font-medium truncate">{t.subject}</div>
                    <div className="flex flex-wrap items-center gap-x-2 text-xs text-slate-400"><span className="text-[#0020F8] font-semibold">{t.number}</span>{t.channel === "email" && <Envelope size={12} />}{t.tags.slice(0, 3).map((g) => <button key={g} type="button" className="hover:text-blue-600" onClick={(e) => { e.stopPropagation(); setTag(g); }}>#{g}</button>)}</div></td>
                  <td className="px-3 py-3">{t.requester_name}{t.requester_type === "customer" && <span className="ml-1 rounded bg-slate-100 px-1.5 text-[10px] text-slate-500">Customer</span>}</td>
                  <td className={`px-3 py-3 font-semibold ${PRIORITY[t.priority]}`}>{label(t.priority)}</td>
                  <td className="px-3 py-3"><StatusPill status={t.status} /><div><ReplyTimer t={t} /></div><div><SlaFlag sla={t.sla} status={t.status} /></div></td>
                  {support && mode !== "mine" && <td className="px-3 py-3">{t.assignee_name || <span className="text-slate-400">Unassigned</span>}</td>}
                  <td className="px-3 py-3 text-slate-500">{when(t.updated_at)}</td>
                </tr>
              ))}
              {list && list.length === 0 && <tr><td colSpan={6} className="p-10 text-center text-slate-400"><Tray size={28} className="mx-auto mb-2" />{mode === "mine" ? "You have not raised any tickets yet" : "No tickets in this view"}</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {showNew && <NewTicketDialog api={api} meta={meta} onClose={() => setShowNew(false)} onDone={() => { setShowNew(false); load(); }} />}
      {showMacros && <MacrosDialog api={api} onClose={() => setShowMacros(false)} />}
    </div>
  );
}

function NewTicketDialog({ api, meta, onClose, onDone }) {
  const [f, setF] = useState({ subject: "", description: "", category: meta.categories[0], priority: "medium" });
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async () => {
    if (!f.subject.trim() || !f.description.trim()) return toast.error("Enter a subject and describe the problem");
    const fd = new FormData();
    Object.entries(f).forEach(([k, v]) => fd.append(k, v));
    files.forEach((file) => fd.append("files", file));
    setBusy(true);
    try { const { data } = await api.post("/tickets", fd); toast.success(data.message); onDone(); }
    catch (e) { toast.error(errText(e, "Could not raise the ticket")); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Raise a ticket</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5"><Label>Subject</Label><Input value={f.subject} onChange={set("subject")} maxLength={200} data-testid="ticket-subject" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5"><Label>Category</Label><select className={`${selectCls} w-full`} value={f.category} onChange={set("category")}>{meta.categories.map((c) => <option key={c}>{c}</option>)}</select></div>
            <div className="space-y-1.5"><Label>Priority</Label><select className={`${selectCls} w-full`} value={f.priority} onChange={set("priority")}>{meta.priorities.map((p) => <option key={p} value={p}>{label(p)}</option>)}</select></div>
          </div>
          <p className="text-xs text-slate-500 -mt-2">Target: first reply within {meta.sla.response_minutes} minutes, solved within {meta.sla.resolve_hours[f.priority]} hours.</p>
          <div className="space-y-1.5"><Label>What is the problem?</Label><textarea rows={5} value={f.description} onChange={set("description")} data-testid="ticket-description" className={areaCls} /></div>
          <div className="space-y-1.5"><Label>Attach files (optional, up to 5, 5 MB each)</Label><input type="file" multiple onChange={(e) => setFiles([...e.target.files])} className="text-sm" /></div>
          <Button className="w-full" onClick={submit} disabled={busy} data-testid="ticket-submit">Raise ticket</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// "From / To / CC" lines shown on every email-style message
function Headers({ from, to, cc, bcc }) {
  const rows = [["From", from], ["To", to], ["CC", cc], ["BCC", bcc]].filter(([, v]) => v);
  return rows.length ? <div className="mb-2 space-y-0.5 text-xs text-slate-500">{rows.map(([k, v]) => <div key={k}><span className="inline-block w-9 font-semibold text-slate-400">{k}</span>{v}</div>)}</div> : null;
}

function TicketView({ api, id, meta, onBack }) {
  const [t, setT] = useState(null);
  const [macros, setMacros] = useState([]);
  const [tab, setTab] = useState("public");
  const [body, setBody] = useState("");
  const [to, setTo] = useState(""), [cc, setCc] = useState(""), [bcc, setBcc] = useState("");
  const [showCc, setShowCc] = useState(false);
  const [then, setThen] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [tagText, setTagText] = useState("");
  const [showMerge, setShowMerge] = useState(false);

  const load = useCallback(async () => {
    try { const { data } = await api.get(`/tickets/${id}`); setT(data); setTo((cur) => cur || data.email.to); }
    catch (e) { toast.error(errText(e, "Could not open the ticket")); onBack(); }
  }, [api, id, onBack]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (meta.can_manage) api.get("/tickets/macros").then((r) => setMacros(r.data)).catch(() => {}); }, [api, meta.can_manage]);

  const change = async (patch) => { try { await api.put(`/tickets/${id}`, patch); await load(); } catch (e) { toast.error(errText(e, "Could not change the ticket")); } };
  const download = async (file) => {
    try { const res = await api.get(`/tickets/attachments/${file.id}`, { responseType: "blob" }); const url = URL.createObjectURL(res.data); const a = document.createElement("a"); a.href = url; a.download = file.name; a.click(); URL.revokeObjectURL(url); }
    catch { toast.error("Could not download the file"); }
  };

  const applyMacro = (mid) => {
    const m = macros.find((x) => x.id === mid); if (!m) return;
    const text = m.body.replaceAll("{{requester}}", t.requester_name || "there").replaceAll("{{agent}}", "Sparkcurv Support").replaceAll("{{ticket}}", t.number);
    setBody((b) => (b ? `${b}\n\n${text}` : text)); setTab("public");
    if (m.set_status) setThen(m.set_status);
  };

  const send = async () => {
    if (!body.trim()) return toast.error("Write a message");
    const internal = tab === "internal";
    const fd = new FormData();
    fd.append("body", body); fd.append("internal", internal);
    if (!internal && t.email.can_email) { fd.append("to", to); fd.append("cc", cc); fd.append("bcc", bcc); }
    files.forEach((f) => fd.append("files", f));
    setBusy(true);
    try {
      const { data } = await api.post(`/tickets/${id}/comments`, fd);
      if (then && then !== t.status) await api.put(`/tickets/${id}`, { status: then });
      data.email_status === "skipped" || data.email_status === "failed" ? toast.warning(data.message) : toast.success(data.message);
      setBody(""); setFiles([]); setCc(""); setBcc(""); setShowCc(false); setThen(""); await load();
    } catch (e) { toast.error(errText(e, "Could not send")); } finally { setBusy(false); }
  };

  const addTag = () => { const v = tagText.trim().toLowerCase(); if (!v) return; setTagText(""); if (!t.tags.includes(v)) change({ tags: [...t.tags, v] }); };
  const Files = ({ list }) => list?.length ? <div className="mt-2 flex flex-wrap gap-2">{list.map((f) => (
    <button key={f.id} type="button" onClick={() => download(f)} className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"><Paperclip size={12} />{f.name} · {size(f.size)}</button>
  ))}</div> : null;

  if (!t) return <p className="text-sm text-slate-500">Loading…</p>;
  const fm = t.first_message;

  return (
    <div className="space-y-4" data-testid="ticket-view">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" size="sm" onClick={onBack} data-testid="ticket-back"><ArrowLeft size={14} className="mr-1" />Back</Button>
        <h2 className="text-lg font-bold">{t.subject}</h2><span className="text-sm font-semibold text-[#0020F8]">{t.number}</span><StatusPill status={t.status} /><ReplyTimer t={t} /><SlaFlag sla={t.sla} status={t.status} />
        {t.merged_into && <span className="text-xs text-slate-500">Merged into {t.merged_into}</span>}
      </div>

      <div className="flex flex-col lg:flex-row gap-5">
        <div className="flex-1 min-w-0 space-y-3">
          <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
            <div className="mb-2 flex items-center gap-2 font-semibold text-slate-800">{t.requester_name}{fm.channel === "email" && <Envelope size={14} className="text-slate-400" />}<span className="ml-auto text-xs font-normal text-slate-400">{when(t.created_at)}</span></div>
            <Headers from={fm.from} to={fm.to} cc={fm.cc} />
            <div className="whitespace-pre-wrap">{t.description}</div><Files list={t.files} />
          </div>

          {t.comments.map((c) => (
            <div key={c.id} className={`rounded-xl border p-4 text-sm ${c.internal ? "border-amber-200 bg-amber-50/70" : c.from_support ? "border-blue-100 bg-blue-50/60" : "border-slate-200 bg-white"}`}>
              <div className="mb-2 flex flex-wrap items-center gap-2 font-semibold text-slate-800">
                {c.author || c.from}{c.from_support && <span className="text-xs font-normal text-blue-600">Support</span>}{c.internal && <span className="text-xs font-normal text-amber-700">Internal note · only the Support Team sees this</span>}
                {c.channel === "email" && !c.internal && <Envelope size={14} className="text-slate-400" />}<span className="ml-auto text-xs font-normal text-slate-400">{when(c.created_at)}</span>
              </div>
              {!c.internal && <Headers from={c.from} to={c.to} cc={c.cc} bcc={c.bcc} />}
              <div className="whitespace-pre-wrap">{c.body}</div><Files list={c.files} />
              {c.email_status && <div className={`mt-2 text-xs font-medium ${SENT[c.email_status]?.[1]}`}>{SENT[c.email_status]?.[0]}</div>}
            </div>
          ))}

          {t.can_reply ? (
            <div className={`rounded-xl border bg-white ${tab === "internal" ? "border-amber-300" : "border-slate-200"}`} data-testid="composer">
              {t.can_manage && (
                <div className="flex border-b border-slate-100 text-sm">
                  {[["public", "Public reply"], ["internal", "Internal note"]].map(([k, name]) => (
                    <button key={k} type="button" onClick={() => setTab(k)} data-testid={`tab-${k}`} className={`px-4 py-2.5 font-medium ${tab === k ? (k === "internal" ? "border-b-2 border-amber-500 text-amber-700" : "border-b-2 border-[#0020F8] text-[#0020F8]") : "text-slate-500"}`}>{name}</button>
                  ))}
                  {macros.length > 0 && (
                    <select className={`${selectCls} ml-auto my-1.5 mr-2`} value="" onChange={(e) => applyMacro(e.target.value)} data-testid="macro-pick"><option value="">Insert template…</option>{macros.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
                  )}
                </div>
              )}
              {tab === "public" && t.can_manage && t.email.can_email && (
                <div className="space-y-1.5 border-b border-slate-100 px-4 py-3 text-sm" data-testid="email-fields">
                  <div className="flex items-center gap-2"><span className="w-10 text-xs font-semibold text-slate-400">From</span><span className="rounded bg-slate-100 px-2 py-1 text-slate-600">{t.email.from}</span></div>
                  <div className="flex items-center gap-2"><span className="w-10 text-xs font-semibold text-slate-400">To</span><Input className="h-8" value={to} onChange={(e) => setTo(e.target.value)} data-testid="mail-to" />
                    {!showCc && <button type="button" className="text-xs text-blue-600 whitespace-nowrap" onClick={() => setShowCc(true)} data-testid="show-cc">CC / BCC</button>}</div>
                  {showCc && <>
                    <div className="flex items-center gap-2"><span className="w-10 text-xs font-semibold text-slate-400">CC</span><Input className="h-8" value={cc} onChange={(e) => setCc(e.target.value)} placeholder="name@company.com, …" data-testid="mail-cc" /></div>
                    <div className="flex items-center gap-2"><span className="w-10 text-xs font-semibold text-slate-400">BCC</span><Input className="h-8" value={bcc} onChange={(e) => setBcc(e.target.value)} placeholder="Hidden from the customer" data-testid="mail-bcc" /></div>
                  </>}
                  {!t.email.mail_on && <p className="text-xs text-amber-600">Email sending is off here, so a reply is saved in the ticket but not emailed.</p>}
                </div>
              )}
              <div className="p-3 space-y-2">
                <textarea rows={4} value={body} onChange={(e) => setBody(e.target.value)} placeholder={tab === "internal" ? "Add a note for the Support Team…" : "Write a reply…"} data-testid="ticket-reply" className={areaCls} />
                <div className="flex flex-wrap items-center gap-3">
                  <input type="file" multiple onChange={(e) => setFiles([...e.target.files])} className="text-xs" />
                  {t.can_manage && <select className={`${selectCls} ml-auto`} value={then} onChange={(e) => setThen(e.target.value)} data-testid="submit-as"><option value="">Keep status ({STATUS[t.status][0]})</option>{Object.entries(STATUS).filter(([k]) => k !== t.status).map(([k, v]) => <option key={k} value={k}>Submit as {v[0]}</option>)}</select>}
                  <Button className={t.can_manage ? "" : "ml-auto"} onClick={send} disabled={busy} data-testid="ticket-send">{tab === "internal" ? "Add note" : "Send"}</Button>
                </div>
              </div>
            </div>
          ) : t.status === "closed" && <p className="text-sm text-slate-500">This ticket is closed. Raise a new ticket if the problem comes back.</p>}
        </div>

        <aside className="lg:w-72 shrink-0 space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3 text-sm" data-testid="ticket-props">
            <div><div className="text-xs font-semibold uppercase text-slate-400">Requester</div><div className="font-medium">{t.requester_name}</div>{t.customer_email && <div className="text-xs text-slate-500 break-all">{t.customer_email}</div>}</div>
            {t.can_manage ? (
              <>
                <div><Label className="text-xs">Assignee</Label>
                  <select className={`${selectCls} w-full`} value={t.assignee_id || ""} onChange={(e) => (e.target.value ? change({ assignee_id: Number(e.target.value) }) : change({ unassign: true }))}>
                    <option value="">Unassigned</option>{meta.assignees.map((a) => <option key={a.id} value={a.id}>{a.name}{a.id === meta.me ? " (me)" : ""}</option>)}</select>
                  {t.assignee_id !== meta.me && meta.assignees.some((a) => a.id === meta.me) && <button type="button" className="mt-1 text-xs text-blue-600" onClick={() => change({ assignee_id: Number(meta.me) })}>Assign to me</button>}</div>
                <div><Label className="text-xs">Status</Label><select className={`${selectCls} w-full`} value={t.status} onChange={(e) => change({ status: e.target.value })}>{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v[0]}</option>)}</select></div>
                <div><Label className="text-xs">Priority</Label><select className={`${selectCls} w-full`} value={t.priority} onChange={(e) => change({ priority: e.target.value })}>{meta.priorities.map((p) => <option key={p} value={p}>{label(p)}</option>)}</select></div>
                <div><Label className="text-xs">Category</Label><select className={`${selectCls} w-full`} value={t.category} onChange={(e) => change({ category: e.target.value })}>{meta.categories.map((c) => <option key={c}>{c}</option>)}</select></div>
                <div><Label className="text-xs">Tags</Label>
                  <div className="mb-1 flex flex-wrap gap-1">{t.tags.map((g) => <span key={g} className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-xs text-blue-700">{g}<button type="button" onClick={() => change({ tags: t.tags.filter((x) => x !== g) })} aria-label={`Remove ${g}`}><X size={10} /></button></span>)}</div>
                  <Input className="h-8" value={tagText} onChange={(e) => setTagText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addTag())} placeholder="Add a tag, press Enter" data-testid="tag-input" /></div>
                <Button variant="outline" size="sm" className="w-full" onClick={() => setShowMerge(true)} data-testid="merge-open"><GitMerge size={14} className="mr-1" />Merge into another ticket</Button>
              </>
            ) : (
              <>
                <div><div className="text-xs font-semibold uppercase text-slate-400">Assigned to</div>{t.assignee_name || "Not yet"}</div>
                <div><div className="text-xs font-semibold uppercase text-slate-400">Priority</div><span className={`font-semibold ${PRIORITY[t.priority]}`}>{label(t.priority)}</span></div>
              </>
            )}
            <div className="border-t pt-3 text-xs text-slate-500 space-y-0.5">
              <div>Raised {when(t.created_at)}</div>
              <div>Reply due {when(t.response_due)}{t.first_response_at && ` · answered ${when(t.first_response_at)}`}</div>
              <div>Solve by {when(t.resolve_due)}</div>
            </div>
          </div>
        </aside>
      </div>
      {showMerge && <MergeDialog api={api} t={t} onClose={() => setShowMerge(false)} onDone={() => { setShowMerge(false); onBack(); }} />}
    </div>
  );
}

function MergeDialog({ api, t, onClose, onDone }) {
  const [num, setNum] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    const n = Number(num.replace(/\D/g, ""));
    if (!n) return toast.error("Enter the ticket number, like TKT-0003");
    setBusy(true);
    try { const { data } = await api.post(`/tickets/${t.id}/merge`, { into_id: n }); toast.success(data.message); onDone(); }
    catch (e) { toast.error(errText(e, "Could not merge")); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-sm">
        <DialogHeader><DialogTitle>Merge {t.number}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">All messages of this ticket move into the ticket you choose, and this one is closed.</p>
        <div className="space-y-1.5"><Label>Merge into ticket number</Label><Input value={num} onChange={(e) => setNum(e.target.value)} placeholder="TKT-0003" data-testid="merge-number" /></div>
        <Button onClick={go} disabled={busy} data-testid="merge-go">Merge</Button>
      </DialogContent>
    </Dialog>
  );
}

function MacrosDialog({ api, onClose }) {
  const [items, setItems] = useState([]);
  const blank = { name: "", body: "", set_status: "" };
  const [f, setF] = useState(blank);
  const [editId, setEditId] = useState(null);
  const load = useCallback(() => api.get("/tickets/macros").then((r) => setItems(r.data)), [api]);
  useEffect(() => { load(); }, [load]);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = async () => {
    try { if (editId) await api.put(`/tickets/macros/${editId}`, f); else await api.post("/tickets/macros", f); setF(blank); setEditId(null); load(); }
    catch (e) { toast.error(errText(e, "Could not save the template")); }
  };
  const remove = async (id) => { try { await api.delete(`/tickets/macros/${id}`); load(); } catch (e) { toast.error(errText(e, "Could not delete")); } };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Reply templates</DialogTitle></DialogHeader>
        <p className="text-xs text-slate-500">Ready-made replies for common questions. Use {"{{requester}}"}, {"{{ticket}}"} and {"{{agent}}"} to fill in names.</p>
        <div className="space-y-2 max-h-48 overflow-y-auto">
          {items.map((m) => (
            <div key={m.id} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm">
              <span className="font-medium">{m.name}</span>{m.set_status && <span className="text-xs text-slate-400">then {STATUS[m.set_status]?.[0]}</span>}
              <Button size="sm" variant="ghost" className="ml-auto" onClick={() => { setEditId(m.id); setF({ name: m.name, body: m.body, set_status: m.set_status }); }}>Edit</Button>
              <Button size="sm" variant="ghost" onClick={() => remove(m.id)}>Delete</Button>
            </div>
          ))}
          {items.length === 0 && <p className="text-sm text-slate-400">No templates yet.</p>}
        </div>
        <div className="space-y-3 border-t pt-3">
          <Input placeholder="Template name" value={f.name} onChange={set("name")} data-testid="macro-name" />
          <textarea rows={4} placeholder="Hi {{requester}}, …" value={f.body} onChange={set("body")} className={areaCls} data-testid="macro-body" />
          <select className={`${selectCls} w-full`} value={f.set_status} onChange={set("set_status")}><option value="">Do not change the status</option>{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>Then set status to {v[0]}</option>)}</select>
          <div className="flex gap-2"><Button className="flex-1" onClick={save} data-testid="macro-save">{editId ? "Save changes" : "Add template"}</Button>{editId && <Button variant="outline" onClick={() => { setEditId(null); setF(blank); }}>Cancel</Button>}</div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
