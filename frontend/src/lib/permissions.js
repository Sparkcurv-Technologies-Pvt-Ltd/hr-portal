// Per-person module access (View / Edit / Delete), granted by superadmins in Role Access. For "approvals": View = see everyone's leave, WFH and permission requests, Create / Edit = give the final approval.
// Keys match the admin sidebar tab ids and the backend's MODULES in app/core/permissions.py.
export const PERMISSION_MODULES = [
  { key: "employees", label: "Employees" },
  { key: "payroll", label: "Payroll & Payslips" },
  { key: "finance", label: "Income & Expense" },
  { key: "change-requests", label: "Change Requests" },
  { key: "attendance", label: "Attendance" },
  { key: "org-chart", label: "Worker Tree" },
  { key: "policy", label: "Company Policy" },
  { key: "holidays", label: "Holidays" },
  { key: "projects", label: "Projects & Tasks" },
  { key: "sales", label: "Sales & Clients" },
  { key: "accounts", label: "Client Accounts" },
  { key: "vault", label: "Vault" },
  { key: "approvals", label: "Leave, WFH & Permission approvals" },
  { key: "support", label: "Support Team (tickets)" },
];
// Modules with their own page outside the Management panel (a grant on them doesn't open the panel)
const OWN_PAGE_MODULES = ["projects", "sales", "accounts", "vault", "approvals", "support"];

export const PERMISSION_ACTIONS = ["view", "edit", "delete"];

export const NO_ACCESS = { view: false, edit: false, delete: false };

// Flip one action, keeping the rules: Edit/Delete turn View on; turning View off clears all three
export function toggleAction(perm, action) {
  const cur = { ...NO_ACCESS, ...(perm || {}) };
  const next = { ...cur, [action]: !cur[action] };
  if (action !== "view" && next[action]) next.view = true;
  if (action === "view" && !next.view) { next.edit = false; next.delete = false; }
  return next;
}

// Roles that can hold management modules (nothing by default). The backend only reports grants
// that count: only those a superadmin made. (An admin who is not a superadmin arrives as role "manager".)
export const GRANTABLE_ROLES = ["manager", "employee"];

// Superadmins (role "admin") can do everything; others need the flag a superadmin saved in user.module_permissions.
// Edit or delete implies view.
export function canDo(user, module, action = "view") {
  if (!user) return false;
  if (user.role === "admin") return true;
  if (!GRANTABLE_ROLES.includes(user.role)) return false;
  const perm = user.module_permissions?.[module];
  if (!perm) return false;
  if (action === "view") return !!(perm.view || perm.edit || perm.delete);
  return !!perm[action];
}

// The management modules this user can open (those without their own page)
export function managementModules(user) {
  return PERMISSION_MODULES.filter(m => !OWN_PAGE_MODULES.includes(m.key) && canDo(user, m.key, "view"));
}

// True when the user can open at least one management module (non-admins an admin granted access)
export function hasAnyModuleAccess(user) {
  return managementModules(user).length > 0;
}
