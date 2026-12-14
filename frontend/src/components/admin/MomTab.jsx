import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash, PencilSimple } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const errText = (e, fallback) => e?.response?.data?.detail || fallback;
const prettyDate = (s) => new Date(`${s}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
const STATUS = {
  in_progress: { label: "In progress", cls: "bg-blue-50 text-blue-700 border-blue-200" },
  completed: { label: "Completed", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  on_hold: { label: "On hold", cls: "bg-amber-50 text-amber-700 border-amber-200" },
};
const StatusPill = ({ status }) => <span className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS[status]?.cls}`}>{STATUS[status]?.label}</span>;

// Morning standup (9:30-9:45 AM): the Reporting Manager records each team member's tasks as In progress, Completed or On hold.
export function MomTab({ api, user }) {
  const [me, setMe] = useState(null);
  const [items, setItems] = useState(null);
  const [missing, setMissing] = useState([]);
  const [editing, setEditing] = useState(null);   // a minutes entry opened by an admin

  const load = useCallback(async () => {
    try {
      const [{ data: m }, { data: list }] = await Promise.all([api.get("/mom/me"), api.get("/mom")]);
      setMe(m); setItems(list);
      if (m.is_admin) setMissing((await api.get("/mom/missing")).data);
    } catch (e) { toast.error(errText(e, "Could not load the minutes")); }
  }, [api]);
  useEffect(() => { load(); }, [load]);

  if (!me || !items) return <p className="text-sm text-slate-500">Loading…</p>;
  const todays = items.find((i) => i.date === me.today && i.manager_id === String(user?.id));

  const setStatus = async (item, index, status) => {
    try { await api.put(`/mom/${item.id}/task/${index}`, { status }); load(); } catch (e) { toast.error(errText(e, "Could not save")); }
  };

  return (
    <div className="max-w-4xl space-y-6" data-testid="mom-tab">
      {me.is_admin && missing.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-sm">
          <div className="font-semibold text-amber-800 mb-2">Today's minutes not added yet</div>
          <div className="flex flex-wrap gap-2">{missing.map((m) => <span key={m.id} className="rounded-full bg-white px-3 py-1 text-amber-800 border border-amber-200">{m.name}</span>)}</div>
        </div>
      )}

      {me.is_manager && (
        <div className="rounded-xl border bg-white p-5" data-testid="mom-today">
          <h2 className="text-lg font-bold mb-1">{todays ? "Today's standup" : "Add today's standup"}</h2>
          <p className="text-sm text-slate-500 mb-4">{prettyDate(me.today)} · standup 9:30 AM – 9:45 AM · one set per day. You can edit it until the end of today.</p>
          <MomForm key={todays?.id || "new"} api={api} team={me.team} initial={todays} onSaved={load}
            save={(payload) => (todays ? api.put(`/mom/${todays.id}`, payload) : api.post("/mom", payload))} />
        </div>
      )}

      {!me.is_manager && !me.is_admin && items.length === 0 && <p className="text-sm text-slate-500">No standup minutes yet. Your Reporting Manager's 9:30 AM standup updates will show here.</p>}

      <div className="space-y-4">
        {items.map((it) => (
          <div key={it.id} className="rounded-xl border bg-white p-5" data-testid={`mom-item-${it.id}`}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-800">{prettyDate(it.date)}</span>
              <span className="text-sm text-slate-500">· 9:30–9:45 AM standup · by {it.manager_name}</span>
              {me.is_admin && it.can_edit && <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setEditing(it)}><PencilSimple size={15} className="mr-1" />Edit</Button>}
            </div>
            {it.attendees.length > 0 && <div className="mt-2 text-sm text-slate-500">Present: {it.attendees.map((a) => a.name).join(", ")}</div>}
            <div className="mt-4 space-y-3">
              {[...new Set(it.tasks.map((t) => t.user_id))].map((uid) => (
                <div key={uid}>
                  <div className="text-sm font-semibold text-slate-800">{it.tasks.find((t) => t.user_id === uid).user_name}</div>
                  <div className="mt-1 space-y-1.5">
                    {it.tasks.map((t, i) => t.user_id !== uid ? null : (
                      <div key={i} className="flex flex-wrap items-center gap-2 text-sm">
                        <span className="text-slate-700">{t.text}</span>
                        {it.can_tick || t.user_id === String(user?.id) ? (
                          <select value={t.status} onChange={(e) => setStatus(it, i, e.target.value)} className="h-7 rounded-md border border-slate-200 bg-white px-1.5 text-xs">
                            {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                          </select>
                        ) : <StatusPill status={t.status} />}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            {it.notes && <p className="mt-4 text-sm text-slate-600 whitespace-pre-wrap border-t pt-3">{it.notes}</p>}
          </div>
        ))}
      </div>

      {editing && (
        <Dialog open onOpenChange={(o) => !o && setEditing(null)}>
          <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
            <DialogHeader><DialogTitle>Edit standup · {prettyDate(editing.date)}<div className="text-sm font-normal text-slate-500">by {editing.manager_name}</div></DialogTitle></DialogHeader>
            <MomForm api={api} team={editing.team} initial={editing} onSaved={() => { setEditing(null); load(); }} save={(payload) => api.put(`/mom/${editing.id}`, payload)} />
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

function MomForm({ team, initial, save, onSaved }) {
  const [notes, setNotes] = useState(initial?.notes || "");
  const [present, setPresent] = useState(initial ? initial.attendees.map((a) => a.id) : team.map((t) => t.id));
  const [tasks, setTasks] = useState(initial ? initial.tasks.map((t) => ({ user_id: t.user_id, text: t.text, status: t.status })) : []);
  const [busy, setBusy] = useState(false);

  const toggle = (id) => setPresent((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id]));
  const setTask = (i, k, v) => setTasks((list) => list.map((t, j) => (j === i ? { ...t, [k]: v } : t)));

  const submit = async () => {
    const filled = tasks.filter((t) => t.text.trim());
    if (!filled.length && !notes.trim()) return toast.error("Add at least one task or a note");
    setBusy(true);
    try {
      await save({ notes, attendee_ids: present.map(Number), tasks: filled.map((t) => ({ ...t, user_id: Number(t.user_id) })) });
      toast.success(initial ? "Standup updated" : "Standup added");
      onSaved();
    } catch (e) { toast.error(errText(e, "Could not save the standup")); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      {team.map((t) => (
        <div key={t.id} className="rounded-lg border border-slate-200 p-3 space-y-2" data-testid={`mom-member-${t.id}`}>
          <div className="flex items-center gap-3">
            <span className="font-semibold text-slate-800">{t.name}</span>
            <label className="flex items-center gap-1.5 text-xs text-slate-500"><input type="checkbox" checked={present.includes(t.id)} onChange={() => toggle(t.id)} />Present</label>
          </div>
          {tasks.map((task, i) => task.user_id !== t.id ? null : (
            <div key={i} className="grid grid-cols-[1fr_auto_auto] gap-2 items-center">
              <Input placeholder="Task / work item" value={task.text} onChange={(e) => setTask(i, "text", e.target.value)} />
              <select className="h-9 rounded-md border border-slate-200 bg-white px-2 text-sm" value={task.status} onChange={(e) => setTask(i, "status", e.target.value)}>
                {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </select>
              <Button type="button" size="icon" variant="ghost" onClick={() => setTasks((l) => l.filter((_, j) => j !== i))} aria-label="Remove task"><Trash size={16} /></Button>
            </div>
          ))}
          <Button type="button" variant="outline" size="sm" onClick={() => setTasks((l) => [...l, { user_id: t.id, text: "", status: "in_progress" }])}><Plus size={14} className="mr-1" />Add task</Button>
        </div>
      ))}
      {team.length === 0 && <p className="text-sm text-slate-500">No team members found.</p>}
      <div className="space-y-1.5">
        <Label htmlFor="mom-notes">Other notes (optional)</Label>
        <textarea id="mom-notes" data-testid="mom-notes" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)}
          className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm" />
      </div>
      <Button onClick={submit} disabled={busy} data-testid="mom-save">{initial ? "Save changes" : "Add standup"}</Button>
    </div>
  );
}
