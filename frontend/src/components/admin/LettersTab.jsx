import { useEffect, useState } from "react";
import { toast } from "sonner";
import { FileText, DownloadSimple } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const TYPES = [
  { id: "internship_offer", label: "Internship Letter", hint: "For a new intern. Needs the start and end dates of the internship." },
  { id: "internship_certificate", label: "Internship Certificate", hint: "For an intern who has finished. Needs the start and end dates." },
  { id: "relieving", label: "Relieving Letter", hint: "For someone leaving. Needs the last working day." },
  { id: "experience", label: "Experience Certificate", hint: "For someone who has left. Needs the last working day." },
];

const today = () => new Date().toISOString().split("T")[0];
const blank = () => ({
  name: "", designation: "", department: "", employee_code: "", letter_date: today(), joining_date: "",
  last_working_date: "", ctc: "", reporting_to: "", address: "", work_location: "Nagercoil", signatory_name: "", signatory_title: "",
});

// Admins and superadmins create letters here. Pick an employee to fill the form, or type a new joiner's details.
export function LettersTab({ api }) {
  const [type, setType] = useState("internship_offer");
  const [form, setForm] = useState(blank);
  const [employees, setEmployees] = useState([]);
  const [busy, setBusy] = useState(false);
  const ended = type !== "offer";
  const intern = type.startsWith("internship");
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  useEffect(() => {
    api.get("/admin/employees").then((r) => setEmployees(r.data || [])).catch(() => setEmployees([]));
  }, [api]);

  const pick = (id) => {
    const emp = employees.find((e) => e.id === id);
    if (!emp) return;
    setForm((f) => ({
      ...f, name: emp.name || "", designation: emp.position || "", department: emp.department || "",
      employee_code: emp.employee_code || "", joining_date: emp.date_of_joining || f.joining_date,
    }));
  };

  const generate = async () => {
    if (!form.name.trim() || !form.designation.trim()) return toast.error("Enter the name and designation");
    if (!form.joining_date) return toast.error("Enter the " + (intern ? "start date" : "joining date"));
    if (ended && !form.last_working_date) return toast.error("Enter the " + (intern ? "end date" : "last working day"));
    setBusy(true);
    try {
      const res = await api.post("/letters/generate", { type, ...form }, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${type}_letter_${form.name.trim().replace(/\W+/g, "_")}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
      toast.success("Letter downloaded");
    } catch (err) {
      let detail = "Could not create the letter";
      try { detail = JSON.parse(await err.response.data.text()).detail || detail; } catch { /* keep default */ }
      toast.error(detail);
    } finally {
      setBusy(false);
    }
  };

  const field = (key, label, props = {}) => (
    <div className="space-y-1.5">
      <Label htmlFor={`letter-${key}`}>{label}</Label>
      <Input id={`letter-${key}`} data-testid={`letter-${key}`} value={form[key]} onChange={set(key)} {...props} />
    </div>
  );

  return (
    <div className="max-w-3xl space-y-6" data-testid="letters-tab">
      <div className="flex flex-wrap gap-2">
        {TYPES.map((t) => (
          <Button key={t.id} type="button" variant={type === t.id ? "default" : "outline"} onClick={() => setType(t.id)} data-testid={`letter-type-${t.id}`}>
            <FileText size={16} className="mr-2" />{t.label}
          </Button>
        ))}
      </div>
      <p className="text-sm text-slate-500">{TYPES.find((t) => t.id === type).hint}</p>

      <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        {employees.length > 0 && (
          <div className="space-y-1.5">
            <Label htmlFor="letter-employee">Fill from an employee (optional)</Label>
            <select id="letter-employee" className="w-full h-9 rounded-md border border-slate-200 bg-white px-3 text-sm" defaultValue="" onChange={(e) => pick(e.target.value)}>
              <option value="">Choose an employee…</option>
              {employees.map((e) => <option key={e.id} value={e.id}>{e.name}{e.employee_code ? ` (${e.employee_code})` : ""}</option>)}
            </select>
          </div>
        )}
        <div className="grid sm:grid-cols-2 gap-4">
          {field("name", "Full name")}
          {field("designation", intern ? "Internship role" : "Designation")}
          {field("department", "Department")}
          {field("employee_code", "Employee ID (optional)")}
          {field("letter_date", "Letter date", { type: "date" })}
          {field("joining_date", intern ? "Start date" : "Joining date", { type: "date" })}
          {ended && field("last_working_date", intern ? "End date" : "Last working day", { type: "date" })}
          {type === "internship_offer" && field("ctc", "Monthly stipend in INR (optional)", { placeholder: "e.g. 10,000" })}
          {type === "offer" && field("ctc", "Annual CTC in INR (optional)", { placeholder: "e.g. 6,00,000" })}
          {(type === "offer" || type === "internship_offer") && field("reporting_to", "Reports to (optional)")}
          {(type === "offer" || type === "internship_offer") && field("address", "Candidate address (optional)", { placeholder: "Street, area, district" })}
          {(type === "offer" || type === "internship_offer") && field("work_location", "Work location")}
          {field("signatory_name", "Signed by (name)")}
          {field("signatory_title", "Signed by (title)", { placeholder: "e.g. Director" })}
        </div>
        <Button onClick={generate} disabled={busy} data-testid="letter-generate">
          <DownloadSimple size={16} className="mr-2" />{busy ? "Creating…" : "Create PDF"}
        </Button>
      </div>
    </div>
  );
}
