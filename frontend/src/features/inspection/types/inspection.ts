export interface InspectionPendingVehicle {
  frame_number: string;
  vehicle_name: string | null;
  sku_color: string | null;
  customer_name: string | null;
  outbound_order_no: string | null;
  needs_plate: boolean;
  needs_inspection: boolean;
  inspection_status: string;
  plate_status: string;
  outbound_at: string | null;
}

export interface VehicleInspectionTaskSummary {
  id: string;
  task_no: string;
  inspection_site_id: string;
  inspector_id: string;
  scheduled_at: string | null;
  status: string;
  remark: string | null;
  created_at: string;
  updated_at: string;
}

export interface VehicleInspectionTaskItem {
  id: string;
  frame_number: string;
  result: string;
  result_remark: string | null;
  result_reverted_at: string | null;
}

export interface VehicleInspectionTaskDetail extends VehicleInspectionTaskSummary {
  items: VehicleInspectionTaskItem[];
}

export interface PlateVehicleRow {
  frame_number: string;
  vehicle_name: string | null;
  sku_color: string | null;
  customer_name: string | null;
  outbound_order_no: string | null;
  plate_status: string;
  plate_number: string | null;
  plate_selection_scheduled_at: string | null;
  plate_selection_site_id: string | null;
  inspection_status: string;
  needs_inspection: boolean;
}
