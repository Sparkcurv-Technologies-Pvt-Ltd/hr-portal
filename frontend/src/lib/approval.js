// Where a pending leave, WFH or permission request is in the two-step approval (reporting manager, then admin)
export function approvalStageText(req) {
  if (req.status !== "pending") return "";
  if (req.awaiting === "manager") return `Waiting for ${req.manager_name || "reporting manager"}`;
  if (req.manager_approved_by) return `Approved by ${req.manager_approved_by} · waiting for admin`;
  return req.awaiting === "admin" ? "Waiting for admin" : "";
}
