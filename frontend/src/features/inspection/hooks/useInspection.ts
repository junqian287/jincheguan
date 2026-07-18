import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelCurrentInspection,
  createInspectionTask,
  fetchInspectionTask,
  fetchInspectionTasks,
  fetchPendingInspectionVehicles,
  fetchPlateVehicles,
  markNumberPicked,
  markPlateShipped,
  recordPlateNumber,
  revertInspectionResult,
  revertNumberPicked,
  revertPlate,
  revertPlateShipment,
  submitInspectionResults,
  updatePlateSelectionSchedule,
} from "@/features/inspection/api/inspection";

const QK = {
  pending: ["inspection", "pending-vehicles"] as const,
  tasks: ["inspection", "tasks"] as const,
  task: (id: string) => ["inspection", "task", id] as const,
  plate: ["inspection", "plate-vehicles"] as const,
};

export function usePendingInspectionVehicles(search: string, enabled = true) {
  return useQuery({
    queryKey: [...QK.pending, search],
    queryFn: () => fetchPendingInspectionVehicles({ search: search || undefined, limit: 200 }),
    enabled,
  });
}

export function useInspectionTasks(enabled = true) {
  return useQuery({
    queryKey: QK.tasks,
    queryFn: () => fetchInspectionTasks({ limit: 200 }),
    enabled,
  });
}

export function useInspectionTask(id: string | null, enabled = true) {
  return useQuery({
    queryKey: id ? QK.task(id) : QK.task(""),
    queryFn: () => fetchInspectionTask(id!),
    enabled: enabled && Boolean(id),
  });
}

export function usePlateVehicles(search: string, enabled = true) {
  return useQuery({
    queryKey: [...QK.plate, search],
    queryFn: () => fetchPlateVehicles({ search: search || undefined, limit: 200 }),
    enabled,
  });
}

export function useCreateInspectionTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createInspectionTask,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: QK.tasks });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

export function useSubmitInspectionResults() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables: {
      taskId: string;
      items: { frame_number: string; result: "passed" | "failed"; result_remark?: string | null }[];
    }) => submitInspectionResults(variables.taskId, { items: variables.items }),
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: QK.tasks });
      void qc.invalidateQueries({ queryKey: QK.task(variables.taskId) });
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

function invalidateInspectionWorkflow(qc: ReturnType<typeof useQueryClient>) {
  void qc.invalidateQueries({ queryKey: QK.pending });
  void qc.invalidateQueries({ queryKey: QK.tasks });
  void qc.invalidateQueries({ queryKey: QK.plate });
  void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
}

export function useCancelCurrentInspection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: cancelCurrentInspection,
    onSuccess: () => invalidateInspectionWorkflow(qc),
  });
}

export function useRevertInspectionResult() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: revertInspectionResult,
    onSuccess: () => invalidateInspectionWorkflow(qc),
  });
}

export function useMarkNumberPicked() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: markNumberPicked,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

export function useUpdatePlateSelectionSchedule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      frame,
      scheduled_at,
      inspection_site_id,
    }: {
      frame: string;
      scheduled_at: string | null;
      inspection_site_id?: string | null;
    }) => updatePlateSelectionSchedule(frame, { scheduled_at, inspection_site_id }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

export function useRevertNumberPicked() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: revertNumberPicked,
    onSuccess: () => invalidateInspectionWorkflow(qc),
  });
}

export function useRecordPlateNumber() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ frame, plate_number }: { frame: string; plate_number: string }) =>
      recordPlateNumber(frame, plate_number),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

export function useRevertPlate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: revertPlate,
    onSuccess: () => invalidateInspectionWorkflow(qc),
  });
}

export function useMarkPlateShipped() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: markPlateShipped,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: ["vehicle-status"] });
    },
  });
}

export function useRevertPlateShipment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: revertPlateShipment,
    onSuccess: () => invalidateInspectionWorkflow(qc),
  });
}
