"use client";

import Image from "next/image";
import { MoreVertical, Edit, Trash2 } from "lucide-react";
import { useState, useRef, useEffect } from "react";
import type { Vehicle } from "@/features/catalog/inventory/types/vehicle";
import {
  getTotalStock,
  getSalePrice,
  getStockBadgeStyle,
  getDisplayImage,
} from "@/features/catalog/inventory/types/vehicle";
import { formatPrice } from "@/shared/lib/utils";

interface VehicleCardProps {
  vehicle: Vehicle;
  onEdit: (vehicle: Vehicle) => void;
  onDelete: (vehicle: Vehicle) => void;
}

export function VehicleCard({ vehicle, onEdit, onDelete }: VehicleCardProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const displayImage = getDisplayImage(vehicle);
  const isVehicle = vehicle.product_type === "整车";
  const isBattery = vehicle.product_type === "电池";

  useEffect(() => {
    setImageFailed(false);
  }, [displayImage]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <div className="bg-white rounded-xl border border-gray-100 overflow-hidden hover:shadow-md transition-shadow group">
      {/* 图片区域 */}
      <div className="relative h-32 overflow-hidden bg-gradient-to-br from-slate-100 via-white to-slate-100">
        {displayImage && !imageFailed ? (
          <>
            <Image
              src={displayImage}
              alt=""
              fill
              aria-hidden="true"
              className="object-cover scale-110 blur-xl opacity-20"
              unoptimized
            />
            <Image
              src={displayImage}
              alt={vehicle.model_name}
              fill
              className="object-contain p-2 group-hover:scale-[1.03] transition-transform duration-300"
              onError={() => setImageFailed(true)}
              unoptimized
            />
          </>
        ) : (
          <div className="w-full h-full flex items-center justify-center text-gray-200">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="currentColor">
              <path d="M21 15a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h3l2-3h4l2 3h3a2 2 0 0 1 2 2z" />
            </svg>
          </div>
        )}

        {/* 三点菜单 */}
        <div
          ref={menuRef}
          className={`absolute top-2 right-2 transition-all duration-200 ${
            menuOpen
              ? "opacity-100 pointer-events-auto"
              : "opacity-0 pointer-events-none group-hover:opacity-100 group-hover:pointer-events-auto"
          }`}
        >
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className="flex h-8 w-8 items-center justify-center rounded-full border border-white/80 bg-white/90 text-slate-600 shadow-[0_8px_24px_rgba(15,23,42,0.12)] backdrop-blur-md transition-all duration-200 hover:scale-[1.03] hover:bg-white hover:text-slate-900"
            aria-label="打开商品菜单"
          >
            <MoreVertical size={16} strokeWidth={2.2} />
          </button>
          {menuOpen && (
            <div className="absolute right-0 top-10 z-10 w-36 overflow-hidden rounded-xl border border-slate-200/80 bg-white/95 py-1.5 shadow-[0_18px_40px_rgba(15,23,42,0.16)] backdrop-blur-md">
              <button
                onClick={() => { setMenuOpen(false); onEdit(vehicle); }}
                className="flex w-full items-center gap-2.5 px-3.5 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                <Edit size={14} />
                修改信息
              </button>
              <button
                onClick={() => { setMenuOpen(false); onDelete(vehicle); }}
                className="flex w-full items-center gap-2.5 px-3.5 py-2.5 text-sm font-medium text-red-600 transition-colors hover:bg-red-50"
              >
                <Trash2 size={14} />
                删除商品
              </button>
            </div>
          )}
        </div>

        {/* 停售角标 */}
        {vehicle.status === "停售" && (
          <div className="absolute bottom-2 left-2 bg-gray-500 text-white text-[10px] px-2 py-0.5 rounded-full">
            停售
          </div>
        )}
      </div>

      {/* 信息区域 */}
      <div className="p-3">
        <h3 className="font-semibold text-gray-900 text-sm leading-5 mb-2 truncate">
          {vehicle.model_name}
        </h3>
        <div className="mb-2">
          <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
            {vehicle.product_type}
          </span>
        </div>

        <div className="space-y-1 text-xs">
          <div className="flex justify-between">
            <span className="text-gray-400">品牌</span>
            <span className="text-gray-700">{vehicle.brand}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-400">
              {isVehicle ? "电池" : isBattery ? "规格" : "所属车型"}
            </span>
            <span className="text-gray-700">
              {isVehicle
                ? vehicle.battery_spec ?? "—"
                : isBattery
                  ? vehicle.battery_spec ?? "—"
                  : vehicle.compatible_model ?? "—"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-400">库存</span>
            <span className={getStockBadgeStyle(totalStock)}>{totalStock}</span>
          </div>
        </div>

        {/* 价格 */}
        <div className="mt-2 pt-2 border-t border-gray-50 flex items-baseline gap-1">
          {salePrice !== null ? (
            <span className="text-blue-600 font-bold text-sm">
              {formatPrice(salePrice)} ¥
            </span>
          ) : (
            <span className="text-gray-400 text-xs">暂无定价</span>
          )}
        </div>
      </div>
    </div>
  );
}
