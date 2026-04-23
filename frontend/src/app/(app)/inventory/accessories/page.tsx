import { ProductManagementPage } from "@/features/catalog/inventory";

export default function AccessoryManagementPage() {
  return (
    <ProductManagementPage
      productType="配件"
      title="配件管理"
      addButtonLabel="新增配件"
    />
  );
}
