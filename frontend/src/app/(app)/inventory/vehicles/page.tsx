import { ProductManagementPage } from "@/features/catalog/inventory";

export default function VehicleManagementPage() {
  return (
    <ProductManagementPage
      productType="整车"
      title="整车管理"
      addButtonLabel="新增整车"
      showVehicleTypeOrder
    />
  );
}
