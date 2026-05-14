import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createInspectionTask,
  fetchInspectionTask,
  fetchInspectionTasks,
  fetchPendingInspectionVehicles,
  fetchPlateVehicles,
  markNumberPicked,
  markPlateShipped,
  recordPlateNumber,
  submitInspectionResults,
} from "@/features/inspection/api/inspection";

const QK = {
  pending: ["inspection", "pending-vehicles"] as const,
  tasks: ["inspection", "tasks"] as const,
  task: (id: string) => ["inspection", "task", id] as const,
  plate: ["inspection", "plate-vehicles"] as const,
};

export function usePendingInspectionVehicles(search: string) {
  return useQuery({
    queryKey: [...QK.pending, search],
    queryFn: () => fetchPendingInspectionVehicles({ search: search || undefined, limit: 200 }),
  });
}

export function useInspectionTasks() {
  return useQuery({
    queryKey: QK.tasks,
    queryFn: () => fetchInspectionTasks({ limit: 200 }),
  });
}

export function useInspectionTask(id: string | null) {
  return useQuery({
    queryKey: id ? QK.task(id) : QK.task(""),
    queryFn: () => fetchInspectionTask(id!),
    enabled: Boolean(id),
  });
}

export function usePlateVehicles(search: string) {
  return useQuery({
    queryKey: [...QK.plate, search],
    queryFn: () => fetchPlateVehicles({ search: search || undefined, limit: 200 }),
  });
}

export function useCreateInspectionTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createInspectionTask,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.pending });
      void qc.invalidateQueries({ queryKey: QK.tasks });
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
    },
  });
}

export function useMarkNumberPicked() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: markNumberPicked,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: QK.pending });
    },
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
    },
  });
}

export function useMarkPlateShipped() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: markPlateShipped,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: QK.plate });
      void qc.invalidateQueries({ queryKey: QK.pending });
    },
  });
}
