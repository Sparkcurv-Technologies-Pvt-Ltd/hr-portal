import { useEffect, useState } from "react";
import { format } from "date-fns";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const label = (day, punch, i) => (i === 0 ? "Login" : day.last && i === day.punches.length - 1 ? "Logout" : "");

// All biometric punches of one employee, date by date, for the month of ``date``
export function PunchHistoryDialog({ api, employeeId, date, onClose }) {
  const [month, setMonth] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => { if (employeeId) setMonth((date || new Date().toLocaleDateString("en-CA")).slice(0, 7)); }, [employeeId, date]);

  useEffect(() => {
    if (!employeeId || !month) return;
    setData(null);
    setError("");
    api.get(`/biometric/employee/${employeeId}`, { params: { month } })
      .then(res => setData(res.data))
      .catch(e => setError(e.response?.data?.detail || "Could not load punches"));
  }, [api, employeeId, month]);

  return (
    <Dialog open={!!employeeId} onOpenChange={open => { if (!open) onClose(); }}>
      <DialogContent className="sm:max-w-lg max-h-[80vh] overflow-y-auto rounded-2xl" data-testid="punch-history">
        <DialogHeader>
          <DialogTitle className="font-['Outfit']">Biometric punches{data ? `: ${data.name}` : ""}</DialogTitle>
        </DialogHeader>
        <input type="month" aria-label="Month" value={month} onChange={e => setMonth(e.target.value)} className="rounded-xl border px-3 h-10 text-sm w-full" />
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!error && !data && <p className="text-sm text-slate-500">Loading…</p>}
        {data && data.days.length === 0 && <p className="text-sm text-slate-500">No punches in this month.</p>}
        {data?.days.map(day => (
          <div key={day.date} className="rounded-xl border border-slate-200 p-3">
            <div className="flex flex-wrap justify-between gap-2 text-sm font-semibold">
              <span>{format(new Date(`${day.date}T00:00:00`), "EEE, d MMM yyyy")}</span>
              <span className="tabular-nums text-slate-600">Login {day.first} · Logout {day.last || "—"}</span>
            </div>
            <ul className="mt-2 space-y-1 text-sm text-slate-600">
              {day.punches.map((p, i) => (
                <li key={`${p.time}-${i}`} className="flex justify-between gap-2">
                  <span className="tabular-nums">{p.time}</span>
                  <span>{[label(day, p, i), p.verify].filter(Boolean).join(" · ")}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </DialogContent>
    </Dialog>
  );
}
