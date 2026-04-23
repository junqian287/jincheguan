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
    <div
      className="overflow-hidden transition-all group"
      style={{
        backgroundColor: "var(--color-surface)",
        border: "1px solid var(--color-hairline)",
        borderRadius: "var(--radius-lg)",
      }}
      onMouseEnter={(e) => (e.currentTarget.style.boxShadow = "var(--shadow-sm)")}
      onMouseLeave={(e) => (e.currentTarget.style.boxShadow = "none")}
    >
      <div className="relative h-32 overflow-hidden" style={{ backgroundColor: "var(--color-surface-muted)" }}>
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
          <div
            className="w-full h-full flex items-center justify-center"
            style={{ color: "var(--color-ink-faint)", opacity: 0.4 }}
          >
            <svg width="32" height="32" viewBox="0 0 24 24" fill="currentColor">
              <path d="M21 15a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h3l2-3h4l2 3h3a2 2 0 0 1 2 2z" />
            </svg>
          </div>
        )}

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
            className="flex h-7 w-7 items-center justify-center transition-all"
            style={{
              borderRadius: "var(--radius-full)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface)",
              color: "var(--color-ink-muted)",
              boxShadow: "var(--shadow-sm)",
            }}
            aria-label="打开商品菜单"
          >
            <MoreVertical size={14} strokeWidth={1.75} />
          </button>
          {menuOpen && (
            <div
              className="absolute right-0 top-9 z-10 w-36 overflow-hidden py-1"
              style={{
                backgroundColor: "var(--color-surface)",
                border: "1px solid var(--color-hairline)",
                borderRadius: "var(--radius-md)",
                boxShadow: "var(--shadow-md)",
              }}
            >
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onEdit(vehicle);
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-[12px] transition-colors"
                style={{ color: "var(--color-ink)" }}
                onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")}
                onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
              >
                <Edit size={13} />
                修改信息
              </button>
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onDelete(vehicle);
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-[12px] transition-colors"
                style={{ color: "var(--color-danger)" }}
                onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = "var(--color-danger-wash)")}
                onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
              >
                <Trash2 size={13} />
                删除商品
              </button>
            </div>
          )}
        </div>

        {vehicle.status === "停售" && (
          <div
            className="absolute bottom-2 left-2 px-2 py-0.5 text-[10px]"
            style={{
              borderRadius: "var(--radius-full)",
              backgroundColor: "var(--color-ink)",
              color: "var(--color-canvas)",
            }}
          >
            停售
          </div>
        )}
      </div>

      <div className="p-3">
        <h3
          className="text-[13px] leading-5 mb-2 truncate tracking-tight"
          style={{ color: "var(--color-ink)", fontWeight: 500 }}
        >
          {vehicle.model_name}
        </h3>
        <div className="mb-2">
          <span className="pill">{vehicle.product_type}</span>
        </div>

        <div className="space-y-1 text-[11.5px]">
          <div className="flex justify-between">
            <span style={{ color: "var(--color-ink-faint)" }}>品牌</span>
            <span style={{ color: "var(--color-ink-muted)" }}>{vehicle.brand}</span>
          </div>
          <div className="flex justify-between">
            <span style={{ color: "var(--color-ink-faint)" }}>{isVehicle ? "电池" : isBattery ? "规格" : "所属车型"}</span>
            <span className="truncate ml-2" style={{ color: "var(--color-ink-muted)" }}>
              {isVehicle ? vehicle.battery_spec ?? "—" : isBattery ? vehicle.battery_spec ?? "—" : vehicle.compatible_model ?? "—"}
            </span>
          </div>
          <div className="flex justify-between">
            <span style={{ color: "var(--color-ink-faint)" }}>库存</span>
            <span className={`font-mono tabular-nums ${getStockBadgeStyle(totalStock)}`}>{totalStock}</span>
          </div>
        </div>

        <div
          className="mt-3 pt-2 flex items-baseline gap-1"
          style={{ borderTop: "1px solid var(--color-hairline)" }}
        >
          {salePrice !== null ? (
            <span className="font-display tabular-nums text-[16px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              ¥{formatPrice(salePrice)}
            </span>
          ) : (
            <span className="text-[11.5px]" style={{ color: "var(--color-ink-faint)" }}>
              暂无定价
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
