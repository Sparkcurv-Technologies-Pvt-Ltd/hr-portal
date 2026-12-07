import { useEffect, useState } from "react";
import { Clock } from "@phosphor-icons/react";

const hm = m => (m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`);

// Late coming per month: your own, your team's, or everyone's, as the server allows
export function LatePanel({ api }) {
  const [period, setPeriod] = useState(() => new Date().toLocaleDateString("en-CA").slice(0, 7));
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const [year, month] = period.split("-").map(Number);
    if (!year || !month) return;
    api.get("/attendance/late-summary", { params: { month, year } })
      .then(res => { setData(res.data); setError(""); })
      .catch(e => setError(e.response?.data?.detail || "Could not load late coming"));
  }, [api, period]);

  const people = data?.people || [];
  return (
    <div className="section-card mt-6" data-testid="late-panel">
      <div className="section-header">
        <div className="min-w-0">
          <h2 className="text-base font-bold font-['Outfit'] flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Clock className="h-5 w-5" weight="duotone" /> Late coming
          </h2>
          <p className="text-xs text-slate-500">Every full 2 hours in a month takes half a day of Earned Leave (or pay, if there is none), after the month ends.</p>
        </div>
        <input type="month" aria-label="Month" value={period} onChange={e => setPeriod(e.target.value)} className="h-9 rounded-md border border-slate-200 px-2 text-sm bg-white" />
      </div>
      {error ? <p className="p-4 text-sm text-red-600">{error}</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                {["Employee", "Late time", "Days late", "EL balance", "EL used", "Pay deducted for", "Status"].map(h => <th key={h} className="px-4 py-2 font-semibold">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {people.map(p => (
                <tr key={p.id} className="border-t border-slate-100">
                  <td className="px-4 py-2">{p.name}</td>
                  <td className="px-4 py-2">{hm(p.total_minutes)}</td>
                  <td className="px-4 py-2" title={p.days.map(d => `${d.date}: ${hm(d.minutes)}`).join("\n")}>{p.days.length}</td>
                  <td className="px-4 py-2">{p.el_balance}</td>
                  <td className="px-4 py-2">{p.el_days || "-"}</td>
                  <td className="px-4 py-2">{p.unpaid_minutes ? hm(p.unpaid_minutes) : "-"}</td>
                  <td className="px-4 py-2 text-slate-500">{p.applied ? "Applied" : "Not applied yet"}</td>
                </tr>
              ))}
              {people.length === 0 && <tr><td colSpan={7} className="px-4 py-4 text-slate-500">Nothing to show.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
