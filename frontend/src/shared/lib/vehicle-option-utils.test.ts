import test from "node:test";
import assert from "node:assert/strict";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";

test("buildVehicleOptionsFromProducts keeps one vehicle option per vehicle", () => {
  const options = buildVehicleOptionsFromProducts(
    [
      {
        vehicle_id: "vehicle-1",
        sku_id: "sku-a",
        label: "车型 A 红",
        model_name: "车型 A",
        brand: "品牌 A",
      },
      {
        vehicle_id: "vehicle-1",
        sku_id: "sku-b",
        label: "车型 A 蓝",
        model_name: "车型 A",
        brand: "品牌 A",
      },
      {
        vehicle_id: "vehicle-2",
        sku_id: "sku-c",
        label: "车型 B",
        model_name: "车型 B",
        brand: "品牌 B",
      },
    ],
    (product) => ({
      vehicle_id: product.vehicle_id,
      label: product.model_name,
      brand: product.brand,
    })
  );

  assert.deepEqual(options, [
    {
      vehicle_id: "vehicle-1",
      label: "车型 A",
      brand: "品牌 A",
    },
    {
      vehicle_id: "vehicle-2",
      label: "车型 B",
      brand: "品牌 B",
    },
  ]);
});

test("mergeVehicleOptions keeps fetched vehicle labels before product-derived fallbacks", () => {
  const merged = mergeVehicleOptions(
    [
      {
        vehicle_id: "vehicle-1",
        label: "车型 A",
      },
    ],
    [],
    {},
    [
      {
        vehicle_id: "vehicle-1",
        label: "车型 A 红",
      },
    ]
  );

  assert.deepEqual(merged, [
    {
      vehicle_id: "vehicle-1",
      label: "车型 A",
    },
  ]);
});

test("mergeVehicleOptions backfills selected vehicles from fallback product-derived options", () => {
  const merged = mergeVehicleOptions(
    [
      {
        vehicle_id: "vehicle-1",
        label: "车型 A",
      },
    ],
    ["vehicle-9"],
    {},
    [
      {
        vehicle_id: "vehicle-9",
        label: "历史车型 Z",
      },
    ]
  );

  assert.deepEqual(merged, [
    {
      vehicle_id: "vehicle-1",
      label: "车型 A",
    },
    {
      vehicle_id: "vehicle-9",
      label: "历史车型 Z",
    },
  ]);
});
