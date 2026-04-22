import { ProductManagementPage } from "@/components/inventory/ProductManagementPage";

export default function BatteryManagementPage() {
  return (
    <ProductManagementPage
      productType="电池"
      title="电瓶管理"
      addButtonLabel="新增电瓶"
    />
  );
}
