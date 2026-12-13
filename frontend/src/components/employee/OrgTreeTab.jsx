import { WorkerTree } from "@/components/common/WorkerTree";
import { TabHeader } from "@/components/employee/EmployeeUi";

export function OrgTreeTab({ api }) {
  return (
    <>
      <TabHeader title="Worker Tree" description="Who reports to whom" />
      <WorkerTree api={api} />
    </>
  );
}
