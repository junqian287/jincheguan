"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Loader2, LogOut, UserCog } from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { useUpdateOwnPassword, useUpdateProfile } from "@/lib/hooks/useUsers";

export default function ProfilePage() {
  const { user, logout, refreshMe } = useAuth();
  const updateProfileMutation = useUpdateProfile();
  const updatePasswordMutation = useUpdateOwnPassword();
  const [realName, setRealName] = useState("");
  const [phone, setPhone] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  useEffect(() => {
    setRealName(user?.real_name ?? "");
    setPhone(user?.phone ?? "");
    setCompanyName(user?.company_name ?? "");
  }, [user]);

  async function handleProfileSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    await updateProfileMutation.mutateAsync({
      real_name: realName,
      phone,
      company_name: user?.is_company_admin ? companyName : undefined,
    });
    await refreshMe();
  }

  async function handlePasswordSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    await updatePasswordMutation.mutateAsync({
      current_password: currentPassword,
      new_password: newPassword,
    });
    setCurrentPassword("");
    setNewPassword("");
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">个人资料</h1>
        <button
          onClick={() => void logout()}
          className="inline-flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
        >
          <LogOut size={16} />
          退出登录
        </button>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <div className="grid gap-5 xl:grid-cols-2">
          <section className="rounded-2xl border border-gray-100 bg-white p-6">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
                <UserCog size={20} />
              </div>
              <div>
                <h2 className="text-base font-semibold text-gray-900">基础信息</h2>
                <p className="mt-1 text-sm text-gray-500">修改你的姓名和联系方式。</p>
              </div>
            </div>
            <form className="mt-6 space-y-4" onSubmit={handleProfileSubmit}>
              <Field label="用户名">
                <input
                  value={user?.username ?? ""}
                  disabled
                  className="h-11 w-full rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm"
                />
              </Field>
              <Field label="姓名">
                <input
                  value={realName}
                  onChange={(e) => setRealName(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="手机号">
                <input
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="角色">
                <input
                  value={user?.role ?? ""}
                  disabled
                  className="h-11 w-full rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm"
                />
              </Field>
              <Field label="公司名称">
                <input
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  disabled={!user?.is_company_admin}
                  placeholder={user?.is_company_admin ? "请输入公司名称" : "仅公司管理员可修改"}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm disabled:bg-gray-50"
                />
              </Field>
              <Field label="公司标识">
                <input
                  value={user?.company_id ?? ""}
                  disabled
                  className="h-11 w-full rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm"
                />
              </Field>
              <button
                type="submit"
                disabled={updateProfileMutation.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:opacity-60"
              >
                {updateProfileMutation.isPending ? <Loader2 size={16} className="animate-spin" /> : null}
                保存资料
              </button>
            </form>
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-6">
            <h2 className="text-base font-semibold text-gray-900">修改密码</h2>
            <p className="mt-1 text-sm text-gray-500">修改后，下次登录需要使用新密码。</p>
            <form className="mt-6 space-y-4" onSubmit={handlePasswordSubmit}>
              <Field label="当前密码">
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="新密码">
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <button
                type="submit"
                disabled={updatePasswordMutation.isPending}
                className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50 disabled:opacity-60"
              >
                {updatePasswordMutation.isPending ? <Loader2 size={16} className="animate-spin" /> : null}
                更新密码
              </button>
            </form>
          </section>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}
