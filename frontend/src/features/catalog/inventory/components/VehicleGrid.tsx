"use client";

import { useMemo } from "react";
import type { Vehicle, VehicleType } from "@/features/catalog/inventory/types/vehicle";
import { VEHICLE_TYPES } from "@/features/catalog/inventory/types/vehicle";
import { VehicleCard } from "./VehicleCard";

interface VehicleGridProps {
  vehicles: Vehicle[];
  onEdit: (vehicle: Vehicle) => void;
  onDelete: (vehicle: Vehicle) => void;
  vehicleTypes?: VehicleType[];
}

interface Group {
  label: string;
  items: Vehicle[];
}

function buildGroups(vehicles: Vehicle[], vehicleTypes: VehicleType[]): Group[] {
  const threeWheelBuckets = new Map<VehicleType, Vehicle[]>();
  const unknownThree: Vehicle[] = [];
  const twoWheel: Vehicle[] = [];
  const batteries: Vehicle[] = [];
  const accessories: Vehicle[] = [];
  const legacy: Vehicle[] = [];

  for (const type of vehicleTypes) {
    threeWheelBuckets.set(type, []);
  }

  for (const vehicle of vehicles) {
    if (vehicle.product_type === "电池") {
      batteries.push(vehicle);
      continue;
    }

    if (vehicle.product_type === "配件") {
      accessories.push(vehicle);
      continue;
    }

    if (vehicle.vehicle_category === "三轮车") {
      if (vehicle.vehicle_type && threeWheelBuckets.has(vehicle.vehicle_type)) {
        threeWheelBuckets.get(vehicle.vehicle_type)?.push(vehicle);
      } else {
        unknownThree.push(vehicle);
      }
      continue;
    }

    if (vehicle.vehicle_category === "两轮车") {
      twoWheel.push(vehicle);
      continue;
    }

    legacy.push(vehicle);
  }

  const groups: Group[] = [];

  for (const type of vehicleTypes) {
    const items = threeWheelBuckets.get(type);
    if (items && items.length > 0) {
      groups.push({ label: `三轮车 · ${type}`, items });
    }
  }

  if (unknownThree.length > 0) {
    groups.push({ label: "三轮车 · 未分类", items: unknownThree });
  }
  if (twoWheel.length > 0) {
    groups.push({ label: "两轮车", items: twoWheel });
  }
  if (batteries.length > 0) {
    groups.push({ label: "电池", items: batteries });
  }
  if (accessories.length > 0) {
    groups.push({ label: "配件", items: accessories });
  }
  if (legacy.length > 0) {
    groups.push({ label: "其他", items: legacy });
  }

  return groups;
}

export function VehicleGrid({
  vehicles,
  onEdit,
  onDelete,
  vehicleTypes = VEHICLE_TYPES,
}: VehicleGridProps) {
  const groups = useMemo(
    () => buildGroups(vehicles, vehicleTypes),
    [vehicleTypes, vehicles]
  );

  if (vehicles.length === 0) {
    return (
      <div
        className="card-flat flex flex-col items-center justify-center py-24"
        style={{ color: "var(--color-ink-faint)" }}
      >
        <svg
          width="44"
          height="44"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.25"
          className="mb-3"
        >
          <circle cx="11" cy="11" r="8" />
          <path d="m21 21-4.35-4.35" />
        </svg>
        <p className="label-caps mb-1">Empty · 无数据</p>
        <p className="text-[13px]">暂无匹配的商品</p>
      </div>
    );
  }

  // 只有一个分组时不显示分组 header，直接平铺
  if (groups.length === 1) {
    return (
      <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3">
        {groups[0].items.map((vehicle) => (
          <VehicleCard
            key={vehicle.id}
            vehicle={vehicle}
            onEdit={onEdit}
            onDelete={onDelete}
          />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {groups.map(({ label, items }) => (
        <section key={label}>
          <div className="flex items-center gap-3 mb-4">
            <div className="flex-1 h-px" style={{ backgroundColor: "var(--color-hairline)" }} />
            <span className="label-caps whitespace-nowrap">{label}</span>
            <div className="flex-1 h-px" style={{ backgroundColor: "var(--color-hairline)" }} />
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3">
            {items.map((vehicle) => (
              <VehicleCard
                key={vehicle.id}
                vehicle={vehicle}
                onEdit={onEdit}
                onDelete={onDelete}
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
