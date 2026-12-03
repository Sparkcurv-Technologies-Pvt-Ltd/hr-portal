import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ArrowLeft, PencilSimple, Envelope, Phone, CalendarBlank, UserCircle, Eye, EyeSlash } from "@phosphor-icons/react";
import { Avatar } from "@/components/common/Avatar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// Professional profile of one employee. `employeeId` is an id or "me". Sections the viewer may not see are not sent by the server.
const fmtDate = v => (v ? new Date(v).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "—");
const fmtTime = v => (v ? new Date(v).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "—");
const money = v => `₹${Number(v || 0).toLocaleString("en-IN")}`;
const statusTone = s => ({ approved: "tone-green", rejected: "tone-red" }[s] || "tone-amber");
const tenure = v => {
  if (!v) return null;
  const months = Math.max(0, Math.floor((Date.now() - new Date(v)) / (30.44 * 864e5)));
  return months >= 12 ? `${Math.floor(months / 12)} yr ${months % 12} mo` : `${months} mo`;
};

function Card({ title, action, children, testId }) {
  return (
    <div className="section-card" data-testid={testId}>
      <div className="section-header">
        <h2 className="text-sm font-bold font-['Outfit'] uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>{title}</h2>
        {action}
      </div>
      {children}
    </div>
  );
}

function Facts({ items }) {
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4 p-5">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</dt>
          <dd className="text-sm font-semibold break-words" style={{ color: "var(--text-primary)" }}>{value === null || value === undefined || value === "" ? "—" : value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Secret({ value }) {
  const [shown, setShown] = useState(false);
  if (!value) return "—";
  const masked = "•".repeat(Math.max(0, value.length - 4)) + value.slice(-4);
  return (
    <span className="inline-flex items-center gap-2 tabular-nums">
      {shown ? value : masked}
      <button type="button" onClick={() => setShown(s => !s)} aria-label={shown ? "Hide" : "Show"}>{shown ? <EyeSlash className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>
    </span>
  );
}

function SimpleTable({ heads, rows, empty }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[480px]">
        <thead><tr>{heads.map(h => <th key={h} className="table-header">{h}</th>)}</tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={heads.length} className="table-cell text-center" style={{ color: "var(--text-muted)" }}>{empty}</td></tr>}
          {rows.map((cells, i) => <tr key={i} className="table-row">{cells.map((c, j) => <td key={j} className="table-cell">{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

const Status = ({ r }) => <span className={`chip ${statusTone(r.status)}`}>{r.status === "pending" && r.manager_approved_by ? "Manager approved" : r.status}</span>;

const EDIT_FIELDS = ["phone", "personal_email", "address", "permanent_address", "emergency_name", "emergency_relation", "emergency_phone", "bank_name", "ifsc", "bank_account", "pan", "aadhaar"];

function EditDialog({ api, p, open, onOpenChange, onSaved }) {
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);
  const withPrivate = !!p.private;

  useEffect(() => {
    if (!open) return;
    setForm({ name: p.name || "", department: p.department || "", position: p.position || "", date_of_birth: p.details?.date_of_birth || "",
      ...Object.fromEntries(EDIT_FIELDS.map(k => [k, (p.contact?.[k] ?? p.private?.[k]) || ""])) });
  }, [open, p]);

  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));
  const field = (k, label, props = {}) => (
    <div className="space-y-1.5">
      <Label className="text-xs font-semibold text-slate-600">{label}</Label>
      {props.area ? <Textarea rows={2} value={form[k] || ""} onChange={set(k)} className="rounded-xl" /> : <Input value={form[k] || ""} onChange={set(k)} className="rounded-xl h-10" placeholder={props.placeholder} data-testid={`profile-edit-${k}`} />}
    </div>
  );

  const save = async () => {
    setSaving(true);
    try {
      if (p.can_edit_job) {
        await api.put(`/admin/employees/${p.id}`, { name: form.name, department: form.department, position: form.position, date_of_birth: form.date_of_birth || null });
      }
      const keys = EDIT_FIELDS.filter(k => withPrivate || p.contact?.[k] !== undefined);
      await api.put(`/employees/${p.id}/profile`, Object.fromEntries(keys.map(k => [k, form[k] || ""])));
      toast.success("Profile updated");
      onOpenChange(false);
      onSaved();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Could not save the profile");
    } finally {
      setSaving(false);
    }
  };

  const heading = t => <p className="text-xs font-bold uppercase tracking-wide pt-2" style={{ color: "var(--text-muted)" }}>{t}</p>;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[88vh] overflow-y-auto">
        <DialogHeader><DialogTitle className="font-['Outfit']">Edit profile</DialogTitle></DialogHeader>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4" data-testid="profile-edit-form">
          {p.can_edit_job && <><div className="sm:col-span-2">{heading("Job details (admin)")}</div>{field("name", "Full name")}{field("department", "Department")}{field("position", "Position")}
            <div className="space-y-1.5"><Label className="text-xs font-semibold text-slate-600">Date of birth</Label><Input type="date" value={form.date_of_birth || ""} onChange={set("date_of_birth")} className="rounded-xl h-10" /></div></>}
          <div className="sm:col-span-2">{heading("Contact")}</div>
          {field("phone", "Mobile number", { placeholder: "+91 98765 43210" })}{field("personal_email", "Personal email")}
          <div className="sm:col-span-2">{field("address", "Current address", { area: true })}</div>
          <div className="sm:col-span-2">{field("permanent_address", "Permanent address", { area: true })}</div>
          <div className="sm:col-span-2">{heading("Emergency contact")}</div>
          {field("emergency_name", "Name")}{field("emergency_relation", "Relationship")}{field("emergency_phone", "Phone")}
          {withPrivate && <>
            <div className="sm:col-span-2">{heading("Bank & ID (private: only you and admins)")}</div>
            {field("bank_name", "Bank name")}{field("ifsc", "IFSC", { placeholder: "SBIN0001234" })}{field("bank_account", "Account number")}{field("pan", "PAN", { placeholder: "ABCDE1234F" })}{field("aadhaar", "Aadhaar (12 digits)")}
          </>}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={() => onOpenChange(false)} className="rounded-xl">Cancel</Button>
          <Button onClick={save} disabled={saving} className="rounded-xl" data-testid="profile-save">{saving ? "Saving…" : "Save changes"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function EmployeeProfile({ api, employeeId, onBack }) {
  const [p, setP] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("overview");
  const [editing, setEditing] = useState(false);

  const load = useCallback(() => {
    api.get(`/employees/${employeeId}/profile`)
      .then(res => { setP(res.data); setError(""); })
      .catch(e => setError(e.response?.data?.detail || "Could not load the profile"));
  }, [api, employeeId]);

  useEffect(() => { setP(null); setTab("overview"); load(); }, [load]);

  if (error) return <div className="section-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>{onBack && <button onClick={onBack} className="underline mb-3 block">Back</button>}{error}</div>;
  if (!p) return <div className="section-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>Loading…</div>;

  const d = p.details, c = p.contact, b = p.private, l = p.leave, a = p.attendance, s = p.salary;
  const tabs = [["overview", "Overview", !!d || !!b], ["leave", "Leave & requests", !!l], ["attendance", "Attendance", !!a], ["salary", "Salary", !!s]].filter(t => t[2]);
  const active = tabs.some(t => t[0] === tab) ? tab : tabs[0]?.[0];
  const tn = d && tenure(d.date_of_joining);

  return (
    <div data-testid="employee-profile">
      {onBack && <button onClick={onBack} className="flex items-center gap-1 text-sm font-semibold mb-3" data-testid="profile-back"><ArrowLeft className="h-4 w-4" /> Back to Employees</button>}

      <div className="section-card overflow-hidden">
        <div className="h-24" style={{ background: "var(--brand-gradient)" }} />
        <div className="px-5 pb-5 -mt-10 flex flex-wrap items-end gap-4">
          <div className="rounded-full p-1 bg-white shadow"><Avatar url={p.avatar_url} name={p.name} size="h-20 w-20" textSize="text-2xl" /></div>
          <div className="min-w-0 flex-1 pt-10 sm:pt-0">
            <h1 className="text-2xl font-bold font-['Outfit']" style={{ color: "var(--text-primary)" }} data-testid="profile-name">{p.name}</h1>
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>{[p.position, p.department].filter(Boolean).join(" · ") || "—"}</p>
            <div className="flex flex-wrap items-center gap-2 mt-2">
              <span className="chip tone-blue capitalize">{p.role}</span>
              {p.employee_code && <span className="chip tone-violet tabular-nums">{p.employee_code}</span>}
              {tn && <span className="chip tone-green">{tn} with us</span>}
            </div>
          </div>
          {(p.can_edit_contact || p.can_edit_job) && (
            <Button onClick={() => setEditing(true)} className="rounded-xl gap-2" data-testid="profile-edit"><PencilSimple className="h-4 w-4" weight="bold" /> Edit profile</Button>
          )}
        </div>
        <div className="px-5 pb-4 flex flex-wrap gap-x-6 gap-y-2 text-sm" style={{ color: "var(--text-muted)" }}>
          <span className="inline-flex items-center gap-2"><Envelope className="h-4 w-4" />{p.email}</span>
          {c?.phone && <span className="inline-flex items-center gap-2"><Phone className="h-4 w-4" />{c.phone}</span>}
          {d?.reporting_manager && <span className="inline-flex items-center gap-2"><UserCircle className="h-4 w-4" />Reports to {d.reporting_manager}</span>}
          {d?.date_of_joining && <span className="inline-flex items-center gap-2"><CalendarBlank className="h-4 w-4" />Joined {fmtDate(d.date_of_joining)}</span>}
        </div>
      </div>

      <div className="flex gap-1 mt-5 border-b overflow-x-auto" role="tablist">
        {tabs.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={active === id} onClick={() => setTab(id)} data-testid={`profile-tab-${id}`}
            className={`px-4 py-2.5 text-sm font-semibold whitespace-nowrap border-b-2 -mb-px ${active === id ? "border-[#0020F8] text-[#0020F8]" : "border-transparent text-slate-500 hover:text-slate-800"}`}>{label}</button>
        ))}
      </div>

      <div className="mt-5 space-y-5">
        {active === "overview" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {d && (
              <Card title="Job details" testId="profile-details">
                <Facts items={[["Employee code", p.employee_code], ["Department", p.department], ["Position", p.position], ["Reporting manager", d.reporting_manager],
                  ["Date of joining", fmtDate(d.date_of_joining)], ["Date of birth", fmtDate(d.date_of_birth)], ["Shift", d.shift || "Default"], ["Role", <span className="capitalize">{p.role}</span>]]} />
              </Card>
            )}
            {c && (
              <Card title="Contact" testId="profile-contact">
                <Facts items={[["Work email", p.email], ["Personal email", c.personal_email], ["Mobile", c.phone], ["Current address", c.address], ["Permanent address", c.permanent_address]]} />
              </Card>
            )}
            {c && (
              <Card title="Emergency contact" testId="profile-emergency">
                <Facts items={[["Name", c.emergency_name], ["Relationship", c.emergency_relation], ["Phone", c.emergency_phone]]} />
              </Card>
            )}
            {b && (
              <Card title="Bank & ID (private)" testId="profile-private">
                <Facts items={[["Bank", b.bank_name], ["IFSC", b.ifsc], ["Account number", <Secret value={b.bank_account} />], ["PAN", <Secret value={b.pan} />], ["Aadhaar", <Secret value={b.aadhaar} />]]} />
              </Card>
            )}
          </div>
        )}

        {active === "leave" && l && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3" data-testid="profile-leave">
              {[["Casual leave left", l.balances.casual], ["Sick leave left", l.balances.sick], ["Marriage leave", l.balances.marriage], ["Loss of pay days", l.balances.loss_of_pay], ["Permission hours left", l.balances.permission_hours]].map(([label, v]) => (
                <div key={label} className="section-card p-4"><p className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</p><p className="text-2xl font-bold font-['Outfit'] tabular-nums">{v ?? 0}</p></div>
              ))}
            </div>
            <Card title="Leave"><SimpleTable heads={["Type", "From", "To", "Days", "Status"]} empty="No leave requests" rows={l.leaves.map(r => [r.leave_type, r.start_date, r.end_date, r.days, <Status r={r} />])} /></Card>
            <Card title="Work from home"><SimpleTable heads={["Date", "Reason", "Status"]} empty="No work from home requests" rows={l.wfh.map(r => [r.date, r.reason, <Status r={r} />])} /></Card>
            <Card title="Permission"><SimpleTable heads={["Date", "Minutes", "Reason", "Status"]} empty="No permission requests" rows={l.permissions.map(r => [r.date, r.duration_minutes, r.reason, <Status r={r} />])} /></Card>
          </>
        )}

        {active === "attendance" && a && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3" data-testid="profile-attendance">
              {[[`Days present (${a.month})`, a.present], ["Short days", a.short_days], ["Biometric days", a.biometric.length]].map(([label, v]) => (
                <div key={label} className="section-card p-4"><p className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</p><p className="text-2xl font-bold font-['Outfit'] tabular-nums">{v}</p></div>
              ))}
            </div>
            <Card title="Portal clock in / out"><SimpleTable heads={["Date", "In", "Out", "Hours", ""]} empty="No attendance this month"
              rows={a.days.map(r => [r.date, fmtTime(r.clock_in), fmtTime(r.clock_out), r.working_hours ? Number(r.working_hours).toFixed(1) : "—", r.is_short_day ? <span className="chip tone-amber">Short day</span> : ""])} /></Card>
            <Card title="Biometric device"><SimpleTable heads={["Date", "First punch", "Last punch", "Punches", "Verified by"]} empty="No biometric punches this month"
              rows={a.biometric.map(r => [r.date, r.first, r.last || "—", r.count, r.verify || "—"])} /></Card>
          </>
        )}

        {active === "salary" && s && (
          <>
            <div className="section-card p-4 max-w-xs" data-testid="profile-salary"><p className="text-xs" style={{ color: "var(--text-muted)" }}>Basic salary (monthly)</p><p className="text-2xl font-bold font-['Outfit'] tabular-nums">{money(s.basic_salary)}</p></div>
            <Card title="Payslips"><SimpleTable heads={["Month", "Basic", "Deductions", "Net pay"]} empty="No payslips yet" rows={s.payslips.map(r => [`${r.month_name} ${r.year}`, money(r.basic_salary), money(r.total_deductions), money(r.net_pay)])} /></Card>
          </>
        )}
      </div>

      <EditDialog api={api} p={p} open={editing} onOpenChange={setEditing} onSaved={load} />
    </div>
  );
}
