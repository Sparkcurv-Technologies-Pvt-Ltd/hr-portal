import { Fingerprint } from "@phosphor-icons/react";

// A look at how ZKTeco biometric punches could appear. Made-up data only: no device, no API, nothing stored.
// Shown on a development server only, so a production build (the live site) never displays it.
// REACT_APP_BIOMETRIC_PREVIEW=true would show it in a build.
const SHOW = process.env.NODE_ENV !== "production" || process.env.REACT_APP_BIOMETRIC_PREVIEW === "true";

const SAMPLE = [
  { pin: "1001", name: "Sample Employee A", in: "09:02", out: "18:11", punches: 4, verify: "Fingerprint", portalIn: "09:05" },
  { pin: "1002", name: "Sample Employee B", in: "09:31", out: "18:40", punches: 2, verify: "Face", portalIn: "09:12" },
  { pin: "1003", name: "Sample Employee C", in: "08:55", out: null, punches: 1, verify: "Fingerprint", portalIn: "08:57" },
  { pin: "1004", name: "Sample Employee D", in: null, out: null, punches: 0, verify: null, portalIn: "10:02" },
];

const minutes = t => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));

// Compares the device's first punch with the portal Login time
function check(row) {
  if (!row.in) return { text: "No biometric punch", tone: "tone-red" };
  const gap = Math.abs(minutes(row.in) - minutes(row.portalIn));
  return gap > 10 ? { text: `Portal login differs by ${gap} min`, tone: "tone-amber" } : { text: "Matches", tone: "tone-green" };
}

export function BiometricPreview() {
  if (!SHOW) return null;
  return (
    <div className="section-card mt-6" data-testid="biometric-preview">
      <div className="section-header">
        <div className="min-w-0">
          <h2 className="text-base font-bold font-['Outfit'] flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Fingerprint className="h-5 w-5" weight="duotone" /> Biometric access (ZKTeco)
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Preview with made-up data. No device is connected and nothing is stored. Not shown on the live site.</p>
        </div>
        <span className="chip tone-amber">Preview</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px]">
          <thead>
            <tr>
              {["Device ID", "Employee", "First punch (in)", "Last punch (out)", "Punches", "Verified by", "Portal login", "Check"].map(h => <th key={h} className="table-header">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {SAMPLE.map(row => {
              const result = check(row);
              return (
                <tr key={row.pin} className="table-row">
                  <td className="table-cell tabular-nums">{row.pin}</td>
                  <td className="table-cell font-semibold">{row.name}</td>
                  <td className="table-cell tabular-nums">{row.in || "—"}</td>
                  <td className="table-cell tabular-nums">{row.out || "—"}</td>
                  <td className="table-cell tabular-nums">{row.punches}</td>
                  <td className="table-cell">{row.verify || "—"}</td>
                  <td className="table-cell tabular-nums">{row.portalIn}</td>
                  <td className="table-cell"><span className={`chip ${result.tone}`}>{result.text}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
