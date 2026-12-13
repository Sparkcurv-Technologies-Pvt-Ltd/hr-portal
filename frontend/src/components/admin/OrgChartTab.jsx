import { WorkerTree } from "@/components/common/WorkerTree";

// Worker Tree in the admin panel: built from each person's Reporting Manager, so there is nothing to type in here.
export function OrgChartTab({ api }) {
  return <WorkerTree api={api} />;
}
