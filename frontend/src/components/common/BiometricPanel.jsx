import { useCallback, useEffect, useState } from "react";
import { Fingerprint } from "@phosphor-icons/react";
import { toast } from "sonner";
import { PunchHistoryDialog } from "@/components/common/PunchHistoryDialog";

const minutes = t => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));

// Compares the device's first punch with the portal Login time
function check(row) {
  if (!row.device_in) return { text: "No biometric punch", tone: "tone-red" };
  if (!row.portal_in) return { text: "Punched, no portal login", tone: "tone-amber" };
  const gap = Math.abs(minutes(row.device_in) - minutes(row.portal_in));
  return gap > 10 ? { text: `Portal login differs by ${gap} min`, tone: "tone-amber" } : { text: "Matches", tone: "tone-green" };
}

// Live punches from the office biometric device (eSSL / ZKTeco). Admins also see the devices and approve them.
export function BiometricPanel({ api }) {
  const [date, setDate] = useState(() => new Date().toLocaleDateString("en-CA"));
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [punchesFor, setPunchesFor] = useState(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get("/biometric/day", { params: { date } });
      setData(res.data);
      setError("");
    } catch (e) {
      setError(e.response?.data?.detail || "Could not load biometric data");
    }
  }, [api, date]);

  useEffect(() => { load(); }, [load]);

  const setApproval = async (serial, approved) => {
    try {
      await api.post(`/biometric/devices/${encodeURIComponent(serial)}/approval`, null, { params: { approved } });
      toast.success(approved ? "Device approved. Punches will be saved." : "Device stopped.");
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Could not change the device");
    }
  };

  const rows = data?.rows || [];
  const devices = data?.devices;
  return (
    <div className="section-card mt-6" data-testid="biometric-panel">
      <div className="section-header">
        <div className="min-w-0">
          <h2 className="text-base font-bold font-['Outfit'] flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Fingerprint className="h-5 w-5" weight="duotone" /> Biometric access
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Punches from the office device, matched to employees by Employee Code. Shown for information; it does not change attendance or salary.</p>
        </div>
        <input type="date" value={date} onChange={e => setDate(e.target.value)} className="rounded-xl border px-3 h-10 text-sm" data-testid="biometric-date" />
      </div>

      {devices && (
        <div className="px-4 pb-3 flex flex-wrap gap-2" data-testid="biometric-devices">
          {devices.length === 0 && <span className="text-xs" style={{ color: "var(--text-muted)" }}>No device has connected yet. On the device set Server Address to this site's domain, port 80 (or 443 with HTTPS), then it appears here.</span>}
          {devices.map(d => (
            <div key={d.serial} className="flex items-center gap-2 rounded-xl border px-3 py-2 text-xs">
              <span className="font-semibold">{d.serial}</span>
              <span style={{ color: "var(--text-muted)" }}>last seen {d.last_seen ? new Date(d.last_seen).toLocaleString() : "never"}</span>
              <span className={`chip ${d.approved ? "tone-green" : "tone-amber"}`}>{d.approved ? "Approved" : "Waiting for approval"}</span>
              <button className="underline font-semibold" onClick={() => setApproval(d.serial, !d.approved)}>{d.approved ? "Stop" : "Approve"}</button>
            </div>
          ))}
        </div>
      )}

      {error && <p className="px-4 pb-4 text-sm" style={{ color: "var(--text-muted)" }}>{error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px]">
          <thead>
            <tr>{["Employee", "First punch (in)", "Last punch (out)", "Punches", "Verified by", "Portal login", "Check"].map(h => <th key={h} className="table-header">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.length === 0 && !error && (
              <tr><td colSpan={7} className="table-cell text-center" style={{ color: "var(--text-muted)" }}>No punches or logins on this date.</td></tr>
            )}
            {rows.map(row => {
              const result = check(row);
              return (
                <tr key={row.employee_id} className="table-row">
                  <td className="table-cell font-semibold"><button type="button" className="underline underline-offset-2" title="See all punches" onClick={() => setPunchesFor(row.employee_id)} data-testid={`punches-${row.employee_id}`}>{row.name}</button> <span className="text-xs font-normal" style={{ color: "var(--text-muted)" }}>{row.employee_code}</span></td>
                  <td className="table-cell tabular-nums">{row.device_in || "—"}</td>
                  <td className="table-cell tabular-nums">{row.device_out || "—"}</td>
                  <td className="table-cell tabular-nums">{row.punches}</td>
                  <td className="table-cell">{row.verified_by || "—"}</td>
                  <td className="table-cell tabular-nums">{row.portal_in || "—"}</td>
                  <td className="table-cell"><span className={`chip ${result.tone}`}>{result.text}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <PunchHistoryDialog api={api} employeeId={punchesFor} date={date} onClose={() => setPunchesFor(null)} />
      {data?.unmatched_ids?.length > 0 && (
        <p className="px-4 py-3 text-xs" style={{ color: "var(--text-muted)" }} data-testid="biometric-unmatched">
          Device IDs with no matching Employee Code: {data.unmatched_ids.join(", ")}. Make the device User ID the same as the Employee Code (or its digits).
        </p>
      )}
    </div>
  );
}
