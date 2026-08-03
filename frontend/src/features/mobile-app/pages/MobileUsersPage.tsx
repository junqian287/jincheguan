"use client";

import { useEffect, useMemo, useState } from "react";
import {
  PERMISSION_OPTIONS,
  ROLE_DESCRIPTIONS,
  ROLE_OPTIONS,
  ROLE_PERMISSION_PRESETS,
  hasPermission,
} from "@/shared/auth/permissions";
import { useUpdateUser, useUsers } from "@/shared/auth/hooks/useUsers";
import type { PermissionCode, User, UserRole, UserStatus } from "@/shared/auth/types/user";
import { useAuth } from "@/shared/auth";
import {
  MaterialSymbol,
  MobileButton,
  MobilePageIntro,
  MobileSectionHeading,
  MobileState,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

const USER_STATUSES: UserStatus[] = ["启用", "停用"];

export function MobileUsersPage() {
  const { user } = useAuth();
  const canManageUsers = hasPermission(user, "users.manage");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<User | null>(null);
  const usersQuery = useUsers(search, canManageUsers);
  const users = useMemo(() => usersQuery.data?.items ?? [], [usersQuery.data?.items]);

  if (!canManageUsers) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <MobileState
          icon="lock"
          title="暂无员工权限"
          text="请联系管理员开通公司账号管理权限后再查看员工与分权设置。"
          tone="warning"
        />
      </div>
    );
  }

  if (editing) {
    return (
      <MobileUserPermissionEditor
        currentUser={user}
        target={editing}
        onBack={() => setEditing(null)}
        onSaved={() => setEditing(null)}
      />
    );
  }

  return (
    <div className="space-y-4">
      <MobilePageIntro
        eyebrow={user?.company_name || "公司账号"}
        title="员工与权限"
        description="角色提供默认权限，也可对每位员工逐项调整。"
        action={<MobileStatusPill tone="blue">{usersQuery.data?.total ?? 0} 人</MobileStatusPill>}
      />

      <MobileSurface className="p-3.5">
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setSearch(searchDraft.trim());
          }}
        >
          <label className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-[12px] border border-[#dfe4eb] bg-[#f9fafb] px-3">
            <MaterialSymbol name="search" size={20} className="text-[#8490a1]" />
            <input
              value={searchDraft}
              onChange={(event) => setSearchDraft(event.target.value)}
              className="min-w-0 flex-1 bg-transparent text-[14px] outline-none"
              placeholder="账号、姓名或手机号"
            />
          </label>
          <MobileButton type="submit" className="shrink-0 px-4">搜索</MobileButton>
        </form>
      </MobileSurface>

      <section className="space-y-3">
        {usersQuery.isLoading ? (
          <MobileState icon="progress_activity" title="正在同步员工" text="请稍候，正在读取公司账号。" />
        ) : usersQuery.isError ? (
          <MobileState icon="cloud_off" title="员工加载失败" text="请检查网络后重试。" tone="danger" />
        ) : users.length === 0 ? (
          <MobileState icon="group_off" title="暂无员工" text="当前搜索条件下没有员工账号。" />
        ) : (
          users.map((item) => (
            <UserCard key={item.id} item={item} onEdit={() => setEditing(item)} />
          ))
        )}
      </section>
    </div>
  );
}

function UserCard({ item, onEdit }: { item: User; onEdit: () => void }) {
  const labels = PERMISSION_OPTIONS.filter((permission) =>
    item.permissions.includes(permission.code)
  ).map((permission) => permission.label);

  return (
    <button
      type="button"
      onClick={onEdit}
      className="w-full rounded-[16px] border border-[#e4e8ef] bg-white p-4 text-left transition hover:border-[#ccd5e2]"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-[#eef3fb] text-[#315b9a]">
          <MaterialSymbol name="person" size={22} filled />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[15px] font-semibold text-[#253147]">
              {item.real_name || item.username}
            </span>
            <MobileStatusPill tone={item.status === "启用" ? "green" : "neutral"}>
              {item.status}
            </MobileStatusPill>
            {item.is_company_admin || item.is_platform_admin ? (
              <MobileStatusPill tone="blue">管理员</MobileStatusPill>
            ) : null}
          </div>
          <div className="mt-1 truncate text-[11px] text-[#7a8394]">
            {item.username} · {item.role} · {item.phone || "未填手机"}
          </div>
        </div>
        <MaterialSymbol name="chevron_right" size={21} className="mt-2 text-[#9aa3b1]" />
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[#edf0f4] pt-3">
        {labels.length > 0 ? (
          labels.slice(0, 6).map((label) => (
            <span key={label} className="rounded-full bg-[#f2f4f7] px-2 py-1 text-[10px] text-[#596579]">
              {label}
            </span>
          ))
        ) : (
          <span className="text-[11px] text-[#9aa3b1]">暂无业务权限</span>
        )}
        {labels.length > 6 ? (
          <span className="rounded-full bg-[#f2f4f7] px-2 py-1 text-[10px] text-[#596579]">
            +{labels.length - 6}
          </span>
        ) : null}
      </div>
    </button>
  );
}

function MobileUserPermissionEditor({
  currentUser,
  target,
  onBack,
  onSaved,
}: {
  currentUser: User | null;
  target: User;
  onBack: () => void;
  onSaved: () => void;
}) {
  const updateMutation = useUpdateUser();
  const [realName, setRealName] = useState(target.real_name);
  const [phone, setPhone] = useState(target.phone || "");
  const [role, setRole] = useState<UserRole>(target.role);
  const [status, setStatus] = useState<UserStatus>(target.status);
  const [permissions, setPermissions] = useState<PermissionCode[]>(target.permissions);
  const permissionSet = useMemo(() => new Set(permissions), [permissions]);
  const permissionsLocked = role === "超级管理员";
  const availableRoles = currentUser?.role === "超级管理员"
    ? ROLE_OPTIONS
    : ROLE_OPTIONS.filter((item) => item !== "超级管理员");

  useEffect(() => {
    setRealName(target.real_name);
    setPhone(target.phone || "");
    setRole(target.role);
    setStatus(target.status);
    setPermissions(target.permissions);
  }, [target]);

  function handleRoleChange(nextRole: UserRole) {
    setRole(nextRole);
    const allowed = new Set(currentUser?.permissions ?? []);
    setPermissions(
      ROLE_PERMISSION_PRESETS[nextRole].filter(
        (code) => nextRole === "超级管理员" || allowed.has(code)
      )
    );
  }

  function togglePermission(code: PermissionCode) {
    if (permissionsLocked || !currentUser?.permissions.includes(code)) return;
    setPermissions((current) => {
      const selected = new Set(current);
      if (selected.has(code)) selected.delete(code);
      else selected.add(code);
      return PERMISSION_OPTIONS.map((item) => item.code).filter((item) => selected.has(item));
    });
  }

  async function save() {
    await updateMutation.mutateAsync({
      id: target.id,
      payload: {
        real_name: realName.trim(),
        phone: phone.trim() || undefined,
        role,
        status,
        permissions: permissionsLocked ? ROLE_PERMISSION_PRESETS.超级管理员 : permissions,
      },
    });
    onSaved();
  }

  return (
    <div className="space-y-5">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex min-h-10 items-center gap-2 text-[13px] font-medium text-[#50617b]"
      >
        <MaterialSymbol name="arrow_back" size={20} />
        返回员工列表
      </button>

      <MobilePageIntro
        eyebrow={target.username}
        title="编辑角色与权限"
        description="保存后，该员工下次访问时会按新权限显示页面与数据。"
      />

      <MobileSurface className="space-y-4 p-4">
        <MobileSectionHeading title="基本信息" />
        <div className="grid grid-cols-2 gap-3">
          <Field label="姓名">
            <input value={realName} onChange={(event) => setRealName(event.target.value)} className={inputClass} />
          </Field>
          <Field label="手机号">
            <input value={phone} onChange={(event) => setPhone(event.target.value)} inputMode="tel" className={inputClass} />
          </Field>
          <Field label="角色">
            <select
              value={role}
              onChange={(event) => handleRoleChange(event.target.value as UserRole)}
              className={inputClass}
            >
              {availableRoles.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </Field>
          <Field label="状态">
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value as UserStatus)}
              className={inputClass}
              disabled={target.id === currentUser?.id}
            >
              {USER_STATUSES.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </Field>
        </div>
        <p className="rounded-[10px] bg-[#f5f7fa] px-3 py-2 text-[11px] leading-5 text-[#667085]">
          {ROLE_DESCRIPTIONS[role]} 你只能授予自己已拥有的权限。
        </p>
      </MobileSurface>

      <section className="space-y-3">
        <MobileSectionHeading
          title="模块权限"
          meta={`${permissionsLocked ? PERMISSION_OPTIONS.length : permissions.length}/${PERMISSION_OPTIONS.length}`}
        />
        <div className="space-y-2">
          {PERMISSION_OPTIONS.map((item) => {
            const checked = permissionsLocked || permissionSet.has(item.code);
            const assignable = permissionsLocked || currentUser?.permissions.includes(item.code);
            return (
              <label
                key={item.code}
                className={`flex min-h-[62px] items-center gap-3 rounded-[14px] border p-3.5 ${
                  checked
                    ? "border-[#c8d7ed] bg-[#f0f5fc]"
                    : "border-[#e4e8ef] bg-white"
                } ${assignable ? "" : "opacity-50"}`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={permissionsLocked || !assignable}
                  onChange={() => togglePermission(item.code)}
                  className="h-4 w-4 accent-[#244f8f]"
                />
                <span className="min-w-0 flex-1">
                  <span className="block text-[13px] font-semibold text-[#344054]">{item.label}</span>
                  <span className="mt-0.5 block text-[11px] text-[#7a8394]">{item.description}</span>
                </span>
                <code className="max-w-[118px] truncate text-[9px] text-[#8a93a3]">{item.code}</code>
              </label>
            );
          })}
        </div>
      </section>

      <div className="sticky bottom-[calc(env(safe-area-inset-bottom)+72px)] z-10 -mx-4 flex gap-2 bg-gradient-to-t from-[#f7f8fb] via-[#f7f8fb] to-transparent px-4 pb-2 pt-6">
        <MobileButton type="button" variant="secondary" className="flex-1" onClick={onBack}>
          取消
        </MobileButton>
        <MobileButton
          type="button"
          className="flex-[2]"
          disabled={updateMutation.isPending || !realName.trim()}
          onClick={() => void save()}
        >
          {updateMutation.isPending ? (
            <MaterialSymbol name="progress_activity" size={19} className="animate-spin" />
          ) : (
            <MaterialSymbol name="save" size={19} />
          )}
          保存权限
        </MobileButton>
      </div>
    </div>
  );
}

const inputClass =
  "h-11 w-full rounded-[10px] border border-[#dfe4eb] bg-white px-3 text-[13px] text-[#344054] outline-none focus:border-[#6f8fbf] disabled:bg-[#f2f4f7]";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[11px] font-medium text-[#667085]">{label}</span>
      {children}
    </label>
  );
}
