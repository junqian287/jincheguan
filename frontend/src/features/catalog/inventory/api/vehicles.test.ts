import test from "node:test";
import assert from "node:assert/strict";
import {
  buildVehicleCreatePayload,
  buildVehicleUpdatePayload,
} from "./vehicles";

test("buildVehicleUpdatePayload omits blank decimal fields in partial updates", () => {
  const payload = buildVehicleUpdatePayload({
    product_type: "整车",
    model_name: "开拓者2-110-405D5标准版",
    cost_price: "",
    sale_price: " ",
    wholesale_price: null,
    motor_power: "",
  });

  assert.equal("cost_price" in payload, false);
  assert.equal("sale_price" in payload, false);
  assert.equal("wholesale_price" in payload, false);
  assert.equal("motor_power" in payload, false);
  assert.equal(payload.product_type, "整车");
  assert.equal(payload.model_name, "开拓者2-110-405D5标准版");
});

test("buildVehicleUpdatePayload preserves zero and parses numeric fields", () => {
  const payload = buildVehicleUpdatePayload({
    motor_power: 0,
    cost_price: "0",
    sale_price: "3899.50",
    wholesale_price: 3400,
  });

  assert.equal(payload.motor_power, 0);
  assert.equal(payload.cost_price, 0);
  assert.equal(payload.sale_price, 3899.5);
  assert.equal(payload.wholesale_price, 3400);
});

test("buildVehicleCreatePayload omits blank prices before JSON serialization", () => {
  const payload = buildVehicleCreatePayload({
    product_type: "整车",
    color_group_id: "550e8400-e29b-41d4-a716-446655440000",
    brand: "金彭",
    model_name: "开拓者2-110-405D5标准版",
    compatible_model: "",
    vehicle_category: "三轮车",
    vehicle_type: "三开",
    motor_power: "",
    battery_spec: "",
    cost_price: "",
    sale_price: "",
    wholesale_price: "",
    image_url: "",
    skus: [{ color: "银白" }],
  });

  const serialized = JSON.parse(JSON.stringify(payload));

  assert.equal("cost_price" in serialized, false);
  assert.equal("sale_price" in serialized, false);
  assert.equal("wholesale_price" in serialized, false);
  assert.equal("motor_power" in serialized, false);
  assert.deepEqual(serialized.skus, [{ color: "银白" }]);
});

test("buildVehicleCreatePayload keeps a selected built-in vehicle image", () => {
  const imageUrl = "/vehicle-image-library/cargo/%E9%94%90%E8%85%BE2%E8%8D%A3%E8%80%80%E7%89%88.avif";
  const payload = buildVehicleCreatePayload({
    product_type: "整车",
    color_group_id: "550e8400-e29b-41d4-a716-446655440000",
    brand: "金彭",
    model_name: "锐腾2荣耀版",
    compatible_model: "",
    vehicle_category: "三轮车",
    vehicle_type: "三开",
    motor_power: "",
    battery_spec: "",
    cost_price: "",
    sale_price: "",
    wholesale_price: "",
    image_url: imageUrl,
    skus: [{ color: "银白" }],
  });

  assert.equal(payload.image_url, imageUrl);
});

test("buildVehicleCreatePayload keeps a user-entered battery name", () => {
  const payload = buildVehicleCreatePayload({
    product_type: "电池",
    color_group_id: null,
    brand: "天能",
    model_name: " 4812金彭专用 ",
    compatible_model: "",
    vehicle_category: null,
    vehicle_type: null,
    motor_power: null,
    battery_spec: "",
    cost_price: "420",
    sale_price: "520",
    wholesale_price: "480",
    image_url: "",
    skus: [],
  });

  const serialized = JSON.parse(JSON.stringify(payload));

  assert.equal(serialized.model_name, "4812金彭专用");
  assert.equal("battery_spec" in serialized, false);
  assert.deepEqual(serialized.skus, []);
});

test("buildVehicleUpdatePayload does not recreate a stocked battery SKU", () => {
  const payload = buildVehicleUpdatePayload({
    product_type: "电池",
    brand: "天能",
    model_name: "4812金彭专用",
    battery_spec: "",
  });

  assert.equal(payload.model_name, "4812金彭专用");
  assert.equal("skus" in payload, false);
});
