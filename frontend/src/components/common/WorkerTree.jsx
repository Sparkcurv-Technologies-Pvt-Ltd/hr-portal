import { useCallback, useEffect, useMemo, useState } from "react";
import { CaretDown, CaretRight, MagnifyingGlass, Minus, Plus, TreeStructure } from "@phosphor-icons/react";
import { Avatar } from "@/components/common/Avatar";
import { useAuth } from "@/contexts/AuthContext";
import "./WorkerTree.css";

const COMPANY = { id: "company", name: "Sparkcurv", position: "Company", company: true };
const START_COLLAPSED_FROM_DEPTH = 3;   // big companies open the first levels only
const BIG = 40;

// Builds the forest from each person's Reporting Manager. People in a reporting loop still appear.
function buildTree(people) {
  const byId = new Map(people.map(p => [p.id, { ...p, children: [] }]));
  const roots = [];
  byId.forEach(node => {
    const parent = node.reporting_manager_id && node.reporting_manager_id !== node.id ? byId.get(node.reporting_manager_id) : null;
    (parent ? parent.children : roots).push(node);
  });
  // Anyone not reachable from a root is in a loop: show the first of them as a root
  const seen = new Set();
  const walk = n => { if (!seen.has(n.id)) { seen.add(n.id); n.children.forEach(walk); } };
  roots.forEach(walk);
  byId.forEach(node => { if (!seen.has(node.id)) { roots.push(node); walk(node); } });
  return roots;
}

const countTeam = n => n.children.reduce((sum, c) => sum + 1 + countTeam(c), 0);

function Card({ node, isMe, isMatch, open, onToggle }) {
  const team = node.children?.length || 0;
  return (
    <div className={`wt-card${node.company ? " is-company" : ""}${isMe ? " is-me" : ""}${isMatch ? " is-match" : ""}`} data-testid={`wt-card-${node.id}`}>
      {node.company ? (
        <div className="mx-auto mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-white/15"><TreeStructure className="h-6 w-6" weight="duotone" /></div>
      ) : (
        <div className="mx-auto mb-2 w-fit"><Avatar url={node.avatar_url} name={node.name} size="h-11 w-11" textSize="text-sm" /></div>
      )}
      <p className="text-sm font-bold leading-tight" style={node.company ? undefined : { color: "var(--text-primary)" }}>
        {node.name}{isMe && <span className="ml-1.5 chip tone-blue align-middle">You</span>}
      </p>
      {node.position && <p className="mt-0.5 text-xs font-medium" style={{ color: node.company ? "#c7d7ff" : "var(--text-muted)" }}>{node.position}</p>}
      {node.department && !node.company && <p className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>{node.department}</p>}
      {team > 0 && (
        <button type="button" className="wt-toggle" onClick={() => onToggle(node.id)} aria-expanded={open} title={open ? "Hide team" : "Show team"} data-testid={`wt-toggle-${node.id}`}>
          {open ? <CaretDown weight="bold" /> : <CaretRight weight="bold" />}{team}
        </button>
      )}
    </div>
  );
}

function Branch({ node, depth, ctx }) {
  const open = !ctx.closed.has(node.id);
  return (
    <li>
      <Card node={node} isMe={node.id === ctx.meId} isMatch={ctx.matches.has(node.id)} open={open} onToggle={ctx.toggle} />
      {node.children.length > 0 && open && (
        <ul>{node.children.map(c => <Branch key={c.id} node={c} depth={depth + 1} ctx={ctx} />)}</ul>
      )}
    </li>
  );
}

// The company chart, built from Reporting Managers. Everyone can see it; nothing here is private.
export function WorkerTree({ api }) {
  const { user } = useAuth();
  const [people, setPeople] = useState(null);
  const [error, setError] = useState("");
  const [closed, setClosed] = useState(new Set());
  const [zoom, setZoom] = useState(1);
  const [query, setQuery] = useState("");

  useEffect(() => {
    api.get("/org-tree").then(r => setPeople(r.data || [])).catch(() => setError("Could not load the Worker Tree"));
  }, [api]);

  const roots = useMemo(() => (people ? buildTree(people) : []), [people]);
  const top = useMemo(() => (roots.length === 1 ? roots[0] : { ...COMPANY, children: roots }), [roots]);

  // Large companies start with the first levels open
  useEffect(() => {
    if (!people || people.length <= BIG) return;
    const shut = new Set();
    const walk = (n, d) => { if (d >= START_COLLAPSED_FROM_DEPTH && n.children.length) shut.add(n.id); n.children.forEach(c => walk(c, d + 1)); };
    walk(top, 0);
    setClosed(shut);
  }, [people, top]);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return new Set();
    return new Set((people || []).filter(p => [p.name, p.position, p.department, p.employee_code].some(v => (v || "").toLowerCase().includes(q))).map(p => p.id));
  }, [people, query]);

  // Searching opens the way down to each match
  useEffect(() => {
    if (!matches.size) return;
    setClosed(prev => {
      const next = new Set(prev);
      const open = (n) => {
        const hit = n.children.map(open).some(Boolean);
        if (hit || matches.has(n.id)) next.delete(n.id);
        return hit || matches.has(n.id);
      };
      open(top);
      return next;
    });
  }, [matches, top]);

  const toggle = useCallback(id => setClosed(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; }), []);
  const collapseAll = () => { const all = new Set(); const walk = n => { if (n.children.length) { all.add(n.id); n.children.forEach(walk); } }; top.children.forEach(walk); setClosed(all); };

  if (error) return <div className="section-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>{error}</div>;
  if (!people) return <div className="section-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>Loading…</div>;
  if (!people.length) return <div className="section-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>No employees yet.</div>;

  const ctx = { closed, toggle, matches, meId: user ? String(user.id) : null };
  return (
    <div className="section-card" data-testid="worker-tree">
      <div className="flex flex-wrap items-center gap-3 p-4">
        <span className="chip tone-blue">{people.length} {people.length === 1 ? "person" : "people"}</span>
        <div className="relative">
          <MagnifyingGlass className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Find a person" aria-label="Find a person" data-testid="wt-search" className="h-10 w-56 rounded-xl border pl-9 pr-3 text-sm" />
        </div>
        <div className="ml-auto flex items-center gap-2 text-xs font-semibold">
          <button type="button" className="underline" onClick={() => setClosed(new Set())}>Open all</button>
          <button type="button" className="underline" onClick={collapseAll}>Close all</button>
          <button type="button" aria-label="Zoom out" className="flex h-9 w-9 items-center justify-center rounded-xl border" onClick={() => setZoom(z => Math.max(0.4, +(z - 0.1).toFixed(1)))}><Minus weight="bold" /></button>
          <button type="button" aria-label="Reset zoom" className="h-9 min-w-[3.25rem] rounded-xl border px-2 tabular-nums" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
          <button type="button" aria-label="Zoom in" className="flex h-9 w-9 items-center justify-center rounded-xl border" onClick={() => setZoom(z => Math.min(1.6, +(z + 0.1).toFixed(1)))}><Plus weight="bold" /></button>
        </div>
      </div>
      <div className="overflow-auto px-4 pb-8 pt-2" style={{ maxHeight: "72vh" }}>
        <div className="wt" style={{ zoom }}>
          <ul><Branch node={top} depth={0} ctx={ctx} /></ul>
        </div>
      </div>
    </div>
  );
}
