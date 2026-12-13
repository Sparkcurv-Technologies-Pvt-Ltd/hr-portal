import { useEffect, useState } from "react";
import { Cake, Confetti, X } from "@phosphor-icons/react";
import { Avatar } from "@/components/common/Avatar";

// "Today's birthdays and work anniversaries" strip at the top of every dashboard. Can be closed for the rest of the day.
export function TodayCelebrations({ api }) {
  const today = new Date().toLocaleDateString("en-CA");
  const key = `sc-celebrations-${today}`;
  const [items, setItems] = useState([]);
  const [hidden, setHidden] = useState(() => { try { return !!localStorage.getItem(key); } catch { return false; } });

  useEffect(() => {
    if (hidden) return;
    api.get("/team-events").then(r => {
      const d = r.data || {};
      setItems([
        ...(d.birthdays || []).filter(p => p.days_until === 0).map(p => ({ ...p, kind: "birthday" })),
        ...(d.anniversaries || []).filter(p => p.days_until === 0).map(p => ({ ...p, kind: "anniversary" })),
      ]);
    }).catch(() => {});
  }, [api, hidden]);

  if (hidden || items.length === 0) return null;
  const close = () => { try { localStorage.setItem(key, "1"); } catch { /* private mode */ } setHidden(true); };

  return (
    <div className="mb-6 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl border px-4 py-3" style={{ background: "linear-gradient(135deg,#eef2ff,#fdf2f8)", borderColor: "#c7d2fe" }} data-testid="today-celebrations">
      <span className="flex items-center gap-2 text-sm font-bold font-['Outfit']" style={{ color: "var(--text-primary)" }}><Confetti className="h-5 w-5" weight="duotone" /> Today</span>
      {items.map(p => (
        <span key={`${p.kind}-${p.id}`} className="flex items-center gap-2 text-sm" style={{ color: "var(--text-primary)" }}>
          <Avatar url={p.avatar_url} name={p.name} size="h-8 w-8" />
          <span><strong>{p.name}</strong>{" "}
            {p.kind === "birthday"
              ? <>birthday <Cake className="inline h-4 w-4" weight="duotone" /></>
              : <>{p.years} {p.years === 1 ? "year" : "years"} at Sparkcurv</>}
          </span>
        </span>
      ))}
      <button type="button" onClick={close} aria-label="Hide for today" className="ml-auto text-slate-500 hover:text-slate-800"><X className="h-4 w-4" /></button>
    </div>
  );
}
