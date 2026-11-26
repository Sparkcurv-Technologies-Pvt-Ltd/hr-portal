import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// Give many employees the same Reporting Manager: pick the manager, tick the people.
export function AssignManagerDialog({ api, employees, open, onOpenChange, onSaved }) {
  const [managerId, setManagerId] = useState("");
  const [picked, setPicked] = useState(new Set());
  const [search, setSearch] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => { if (open) { setManagerId(""); setPicked(new Set()); setSearch(""); setOnlyMissing(false); } }, [open]);

  const people = useMemo(() => [...employees].sort((a, b) => a.name.localeCompare(b.name)), [employees]);
  const nameOf = useMemo(() => Object.fromEntries(people.map(p => [String(p.id), p.name])), [people]);
  const shown = people.filter(p => p.role !== "admin" && String(p.id) !== managerId && (!onlyMissing || !p.reporting_manager_id) && p.name.toLowerCase().includes(search.trim().toLowerCase()));
  const allShown = shown.length > 0 && shown.every(p => picked.has(String(p.id)));
  const chosen = [...picked].filter(id => id !== managerId);

  const toggle = (ids, on) => setPicked(prev => {
    const next = new Set(prev);
    ids.forEach(id => (on ? next.add(id) : next.delete(id)));
    return next;
  });

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/admin/employees/reporting-manager", { manager_id: Number(managerId), employee_ids: chosen.map(Number) });
      toast.success(data.message);
      onOpenChange(false);
      onSaved();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to assign the Reporting Manager");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg rounded-2xl" data-testid="assign-manager-dialog">
        <DialogHeader><DialogTitle className="font-['Outfit']">Assign Reporting Manager</DialogTitle></DialogHeader>
        <label className="block">
          <span className="text-xs font-semibold text-slate-600 block mb-1">Reporting Manager</span>
          <select data-testid="assign-manager-select" value={managerId} onChange={e => setManagerId(e.target.value)} className="w-full h-10 rounded-lg border px-3 text-sm" style={{ borderColor: "var(--border-color)", background: "var(--surface)", color: "var(--text-primary)" }}>
            <option value="">Choose a person</option>
            {people.map(p => <option key={p.id} value={String(p.id)}>{p.name} ({p.role})</option>)}
          </select>
        </label>
        <Input placeholder="Search employees" value={search} onChange={e => setSearch(e.target.value)} className="h-9 rounded-lg text-sm" data-testid="assign-manager-search" />
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" className="h-4 w-4 accent-[#0020F8]" checked={allShown} onChange={e => toggle(shown.map(p => String(p.id)), e.target.checked)} data-testid="assign-manager-all" />
            Select all shown ({shown.length})
          </label>
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" className="h-4 w-4 accent-[#0020F8]" checked={onlyMissing} onChange={e => setOnlyMissing(e.target.checked)} />
            Only those without one
          </label>
        </div>
        <div className="max-h-64 overflow-y-auto rounded-lg border divide-y" style={{ borderColor: "var(--border-color)" }}>
          {shown.map(p => (
            <label key={p.id} className="flex items-center gap-3 px-3 py-2 text-sm cursor-pointer">
              <input type="checkbox" className="h-4 w-4 accent-[#0020F8]" data-testid={`assign-manager-emp-${p.id}`} checked={picked.has(String(p.id))} onChange={e => toggle([String(p.id)], e.target.checked)} />
              <span className="font-semibold">{p.name}</span>
              <span className="ml-auto text-xs" style={{ color: "var(--text-muted)" }}>{nameOf[String(p.reporting_manager_id)] || "No Reporting Manager"}</span>
            </label>
          ))}
          {shown.length === 0 && <p className="px-3 py-4 text-sm text-slate-500">No employees match.</p>}
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="outline" className="rounded-xl" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button className="rounded-xl bg-[#0020F8] hover:bg-[#0019C4] text-white" disabled={!managerId || !chosen.length || saving} onClick={save} data-testid="assign-manager-save">
            {saving ? "Saving…" : `Assign to ${chosen.length}`}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
