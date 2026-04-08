"use client";

import type { Vehicle, VehicleType } from "@/types/vehicle";
import { VEHICLE_TYPES } from "@/types/vehicle";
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
  const groups: Group[] = [];

  // 三轮车：按子类型分组，保持固定顺序
  for (const type of vehicleTypes) {
    const items = vehicles.filter(
      (v) => v.vehicle_category === "三轮车" && v.vehicle_type === type
    );
    if (items.length > 0) groups.push({ label: `三轮车 · ${type}`, items });
  }

  // 三轮车中未分类（vehicle_type 为空）
  const unknownThree = vehicles.filter(
    (v) => v.vehicle_category === "三轮车" && !v.vehicle_type
  );
  if (unknownThree.length > 0)
    groups.push({ label: "三轮车 · 未分类", items: unknownThree });

  // 两轮车
  const twoWheel = vehicles.filter((v) => v.vehicle_category === "两轮车");
  if (twoWheel.length > 0) groups.push({ label: "两轮车", items: twoWheel });

  // 旧数据兜底：没有 vehicle_category 的
  const legacy = vehicles.filter((v) => !v.vehicle_category);
  if (legacy.length > 0) groups.push({ label: "其他", items: legacy });

  return groups;
}

export function VehicleGrid({
  vehicles,
  onEdit,
  onDelete,
  vehicleTypes = VEHICLE_TYPES,
}: VehicleGridProps) {
  if (vehicles.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-gray-400">
        <svg
          width="48"
          height="48"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          className="mb-3"
        >
          <circle cx="11" cy="11" r="8" />
          <path d="m21 21-4.35-4.35" />
        </svg>
        <p className="text-sm">暂无匹配的车型</p>
      </div>
    );
  }

  const groups = buildGroups(vehicles, vehicleTypes);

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
            <div className="flex-1 h-px bg-gray-200" />
            <span className="text-xs font-medium text-gray-400 whitespace-nowrap">
              {label}
            </span>
            <div className="flex-1 h-px bg-gray-200" />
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
