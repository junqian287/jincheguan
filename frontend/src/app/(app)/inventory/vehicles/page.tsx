import { ProductManagementPage } from "@/features/catalog/inventory";

export default function VehicleManagementPage() {
  return (
    <ProductManagementPage
      productType="整车"
      addButtonLabel="新建车型"
      showVehicleTypeOrder
    />
  );
}
