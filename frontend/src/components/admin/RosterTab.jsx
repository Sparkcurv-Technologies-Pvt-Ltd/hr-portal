import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { CaretLeft, CaretRight, Copy, GearSix, Trash, Plus, UsersThree } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parse = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const mondayOf = (d) => addDays(d, -((d.getDay() + 6) % 7));
const DAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const errText = (e, fallback) => e?.response?.data?.detail || fallback;
const timeText = (s) => (s.is_off ? "Day off" : `${s.start_time}–${s.end_time}`);

// Admin / HR plan the roster on a weekly grid; everybody else sees only their own shifts.
export function RosterTab({ api }) {
  const [weekStart, setWeekStart] = useState(() => mondayOf(new Date()));
  const [data, setData] = useState(null);
  const [pick, setPick] = useState(null);        // { user, date } cell being changed
  const [showShifts, setShowShifts] = useState(false);
  const [showFill, setShowFill] = useState(false);
  const [showCopy, setShowCopy] = useState(false);

  const canEdit = !!data?.can_edit;
  const span = canEdit ? 7 : 14;                 // employees see two weeks ahead
  const days = useMemo(() => Array.from({ length: span }, (_, i) => addDays(weekStart, i)), [weekStart, span]);

  const load = useCallback(async () => {
    try {
      const { data: d } = await api.get("/roster", { params: { start: iso(weekStart), end: iso(addDays(weekStart, 13)) } });
      setData(d);
    } catch (e) { toast.error(errText(e, "Could not load the roster")); }
  }, [api, weekStart]);
  useEffect(() => { load(); }, [load]);

  const shiftById = useMemo(() => Object.fromEntries((data?.shifts || []).map((s) => [s.id, s])), [data]);
  const cell = useMemo(() => {
    const m = {};
    (data?.entries || []).forEach((e) => { m[`${e.user_id}|${e.date}`] = e.shift_id; });
    return m;
  }, [data]);

  const assign = async (shiftId) => {
    try {
      await api.put("/roster/entry", { user_id: Number(pick.user.id), date: pick.date, shift_id: shiftId ? Number(shiftId) : null });
      setPick(null);
      load();
    } catch (e) { toast.error(errText(e, "Could not save")); }
  };

  if (!data) return <p className="text-sm text-slate-500">Loading…</p>;
  const today = iso(new Date());
  const label = `${days[0].toLocaleDateString("en-GB", { day: "numeric", month: "short" })} – ${days[span - 1].toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`;

  return (
    <div className="space-y-5" data-testid="roster-tab">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="icon" onClick={() => setWeekStart(addDays(weekStart, -7))} aria-label="Previous week"><CaretLeft size={16} /></Button>
        <Button variant="outline" onClick={() => setWeekStart(mondayOf(new Date()))}>This week</Button>
        <Button variant="outline" size="icon" onClick={() => setWeekStart(addDays(weekStart, 7))} aria-label="Next week"><CaretRight size={16} /></Button>
        <span className="text-sm font-semibold text-slate-700 ml-1">{label}</span>
        {canEdit && (
          <div className="ml-auto flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setShowFill(true)} data-testid="roster-fill"><UsersThree size={16} className="mr-2" />Assign shift to many</Button>
            <Button variant="outline" onClick={() => setShowCopy(true)} data-testid="roster-copy"><Copy size={16} className="mr-2" />Repeat this week</Button>
            <Button variant="outline" onClick={() => setShowShifts(true)} data-testid="roster-shifts"><GearSix size={16} className="mr-2" />Shifts</Button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {data.shifts.map((s) => (
          <span key={s.id} className="inline-flex items-center gap-2 rounded-full border border-white/70 bg-white/60 px-3 py-1 text-xs font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: s.color }} />{s.name}<span className="text-slate-400">{timeText(s)}</span>
          </span>
        ))}
      </div>

      {canEdit ? (
        <div className="rounded-xl border bg-white overflow-x-auto">
          <table className="w-full min-w-[860px] text-sm">
            <thead>
              <tr>
                <th className="sticky left-0 z-10 text-left px-4 py-3 font-semibold text-slate-600 bg-white/70 backdrop-blur w-52">Employee</th>
                {days.map((d) => (
                  <th key={iso(d)} className={`px-2 py-3 text-center font-semibold ${iso(d) === today ? "text-[#0020F8]" : "text-slate-600"}`}>
                    {DAY[(d.getDay() + 6) % 7]}<div className="text-xs font-normal">{d.getDate()} {d.toLocaleDateString("en-GB", { month: "short" })}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.users.map((u) => (
                <tr key={u.id} className="border-t border-slate-100">
                  <td className="sticky left-0 z-10 px-4 py-2 bg-white/70 backdrop-blur"><div className="font-medium text-slate-800">{u.name}</div><div className="text-xs text-slate-400">{u.department}</div></td>
                  {days.map((d) => {
                    const s = shiftById[cell[`${u.id}|${iso(d)}`]];
                    return (
                      <td key={iso(d)} className="p-1">
                        <button type="button" onClick={() => setPick({ user: u, date: iso(d) })} data-testid={`roster-cell-${u.id}-${iso(d)}`}
                          className="w-full h-11 rounded-lg text-xs font-semibold transition hover:opacity-80 hover:ring-2 hover:ring-blue-300"
                          style={s ? { background: `${s.color}22`, color: s.color, border: `1px solid ${s.color}55` } : { background: "rgba(148,163,184,0.08)", color: "#94A3B8", border: "1px dashed #CBD5E1" }}>
                          {s ? s.name : "+"}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
              {data.users.length === 0 && <tr><td colSpan={8} className="p-6 text-center text-slate-400">No employees yet</td></tr>}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3" data-testid="my-shifts">
          {days.map((d) => {
            const s = shiftById[cell[`${data.users[0]?.id}|${iso(d)}`]];
            return (
              <div key={iso(d)} className={`rounded-xl border bg-white p-4 ${iso(d) === today ? "ring-2 ring-blue-400" : ""}`}>
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{DAY[(d.getDay() + 6) % 7]} · {d.getDate()} {d.toLocaleDateString("en-GB", { month: "short" })}</div>
                {s ? (
                  <div className="mt-2 flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: s.color }} /><span className="font-semibold text-slate-800">{s.name}</span><span className="text-sm text-slate-500">{s.is_off ? "" : timeText(s)}</span></div>
                ) : <div className="mt-2 text-sm text-slate-400">Not planned yet</div>}
              </div>
            );
          })}
        </div>
      )}

      {/* Pick a shift for one cell */}
      <Dialog open={!!pick} onOpenChange={(o) => !o && setPick(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader><DialogTitle>{pick?.user.name}<div className="text-sm font-normal text-slate-500">{pick && parse(pick.date).toDateString()}</div></DialogTitle></DialogHeader>
          <div className="grid gap-2">
            {data.shifts.map((s) => (
              <Button key={s.id} variant="outline" className="justify-start" onClick={() => assign(s.id)} data-testid={`roster-pick-${s.name}`}>
                <span className="h-3 w-3 rounded-full mr-3" style={{ background: s.color }} />{s.name}<span className="ml-auto text-xs text-slate-400">{timeText(s)}</span>
              </Button>
            ))}
            <Button variant="ghost" className="text-slate-500" onClick={() => assign(null)}>Clear this day</Button>
          </div>
        </DialogContent>
      </Dialog>

      {showFill && <FillDialog api={api} data={data} weekStart={weekStart} onClose={() => setShowFill(false)} onDone={() => { setShowFill(false); load(); }} />}
      {showCopy && <CopyDialog api={api} weekStart={weekStart} onClose={() => setShowCopy(false)} onDone={() => { setShowCopy(false); load(); }} />}
      {showShifts && <ShiftsDialog api={api} shifts={data.shifts} onClose={() => setShowShifts(false)} onChanged={load} />}
    </div>
  );
}

const selectCls = "w-full h-9 rounded-md border border-slate-200 bg-white px-3 text-sm";

function FillDialog({ api, data, weekStart, onClose, onDone }) {
  const [ids, setIds] = useState([]);
  const [start, setStart] = useState(iso(weekStart));
  const [end, setEnd] = useState(iso(addDays(weekStart, 6)));
  const [shift, setShift] = useState(data.shifts[0]?.id || "");
  const [skipSun, setSkipSun] = useState(false);
  const toggle = (id) => setIds((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id]));
  const save = async () => {
    if (!ids.length) return toast.error("Pick at least one employee");
    try {
      const { data: r } = await api.post("/roster/fill", { user_ids: ids.map(Number), start, end, shift_id: shift ? Number(shift) : null, skip_sundays: skipSun });
      toast.success(r.message); onDone();
    } catch (e) { toast.error(errText(e, "Could not save")); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader><DialogTitle>Assign a shift to many people</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="max-h-48 overflow-y-auto rounded-md border border-slate-200 p-2 space-y-1">
            <label className="flex items-center gap-2 px-1 text-sm font-medium"><input type="checkbox" checked={ids.length === data.users.length} onChange={(e) => setIds(e.target.checked ? data.users.map((u) => u.id) : [])} />Select all</label>
            {data.users.map((u) => <label key={u.id} className="flex items-center gap-2 px-1 text-sm"><input type="checkbox" checked={ids.includes(u.id)} onChange={() => toggle(u.id)} />{u.name}<span className="text-xs text-slate-400">{u.department}</span></label>)}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5"><Label>From</Label><Input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></div>
            <div className="space-y-1.5"><Label>To</Label><Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></div>
          </div>
          <div className="space-y-1.5"><Label>Shift</Label>
            <select className={selectCls} value={shift} onChange={(e) => setShift(e.target.value)}>
              {data.shifts.map((s) => <option key={s.id} value={s.id}>{s.name} ({timeText(s)})</option>)}
              <option value="">Clear these days</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={skipSun} onChange={(e) => setSkipSun(e.target.checked)} />Skip Sundays</label>
          <Button className="w-full" onClick={save} data-testid="roster-fill-save">Save</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function CopyDialog({ api, weekStart, onClose, onDone }) {
  const [repeat, setRepeat] = useState(3);
  const save = async () => {
    try {
      const { data: r } = await api.post("/roster/copy", { week_start: iso(weekStart), repeat: Number(repeat) });
      toast.success(r.message); onDone();
    } catch (e) { toast.error(errText(e, "Could not copy")); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-sm">
        <DialogHeader><DialogTitle>Repeat this week</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">Copies the shifts of the week starting {parse(iso(weekStart)).toDateString()} onto the following weeks. Shifts already planned in those weeks are replaced.</p>
        <div className="space-y-1.5"><Label>Number of following weeks (1–8)</Label><Input type="number" min={1} max={8} value={repeat} onChange={(e) => setRepeat(e.target.value)} /></div>
        <Button className="w-full" onClick={save} data-testid="roster-copy-save">Copy</Button>
      </DialogContent>
    </Dialog>
  );
}

const blankShift = { name: "", start_time: "09:00", end_time: "17:00", color: "#2563EB", is_off: false };

function ShiftsDialog({ api, shifts, onClose, onChanged }) {
  const [form, setForm] = useState(blankShift);
  const [editId, setEditId] = useState(null);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));
  const save = async () => {
    try {
      if (editId) await api.put(`/roster/shifts/${editId}`, form); else await api.post("/roster/shifts", form);
      setForm(blankShift); setEditId(null); onChanged();
    } catch (e) { toast.error(errText(e, "Could not save the shift")); }
  };
  const remove = async (id) => {
    try { await api.delete(`/roster/shifts/${id}`); onChanged(); } catch (e) { toast.error(errText(e, "Could not delete")); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader><DialogTitle>Shifts</DialogTitle></DialogHeader>
        <div className="space-y-2 max-h-56 overflow-y-auto">
          {shifts.map((s) => (
            <div key={s.id} className="flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm">
              <span className="h-3 w-3 rounded-full" style={{ background: s.color }} /><span className="font-medium">{s.name}</span><span className="text-slate-400">{timeText(s)}</span>
              <Button size="sm" variant="ghost" className="ml-auto" onClick={() => { setEditId(s.id); setForm({ name: s.name, start_time: s.start_time || "09:00", end_time: s.end_time || "17:00", color: s.color, is_off: s.is_off }); }}>Edit</Button>
              <Button size="icon" variant="ghost" onClick={() => remove(s.id)} aria-label={`Delete ${s.name}`}><Trash size={16} /></Button>
            </div>
          ))}
        </div>
        <div className="space-y-3 border-t pt-4">
          <div className="text-sm font-semibold">{editId ? "Edit shift" : "Add a shift"}</div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5 col-span-2"><Label>Name</Label><Input value={form.name} onChange={set("name")} data-testid="shift-name" /></div>
            {!form.is_off && <>
              <div className="space-y-1.5"><Label>Start</Label><Input type="time" value={form.start_time} onChange={set("start_time")} /></div>
              <div className="space-y-1.5"><Label>End</Label><Input type="time" value={form.end_time} onChange={set("end_time")} /></div>
            </>}
            <div className="space-y-1.5"><Label>Colour</Label><Input type="color" value={form.color} onChange={set("color")} className="h-9 p-1" /></div>
            <label className="flex items-center gap-2 text-sm self-end pb-2"><input type="checkbox" checked={form.is_off} onChange={set("is_off")} />Day off (no timings)</label>
          </div>
          <div className="flex gap-2">
            <Button className="flex-1" onClick={save} data-testid="shift-save"><Plus size={16} className="mr-2" />{editId ? "Save changes" : "Add shift"}</Button>
            {editId && <Button variant="outline" onClick={() => { setEditId(null); setForm(blankShift); }}>Cancel</Button>}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
