"use client";

import { type FormEvent, useState } from "react";
import { useAuth } from "@/shared/auth";
import {
  MaterialSymbol,
  MobileButton,
  MobileState,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

export function MobileLoginPage({ redirectTo }: { redirectTo: string }) {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("请输入账号和密码");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login({ username: username.trim(), password }, redirectTo);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "登录失败，请稍后重试");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="jcg-mobile-app min-h-dvh bg-[#f7f8fb] px-5 pb-[max(24px,env(safe-area-inset-bottom))] pt-[max(56px,env(safe-area-inset-top))] text-[#172033]">
      <div className="mx-auto w-full max-w-[420px]">
        <div className="mb-10">
          <div className="grid h-14 w-14 place-items-center rounded-[18px] bg-[#244f8f] text-white shadow-[0_10px_24px_rgba(36,79,143,0.18)]">
            <MaterialSymbol name="two_wheeler" size={29} />
          </div>
          <h1 className="mt-7 text-[30px] font-semibold tracking-[-0.035em]">登录云车管</h1>
          <p className="mt-2 text-[13px] leading-5 text-[#667085]">
            电动车门店商品、库存、销售与经营管理
          </p>
        </div>

        <MobileSurface className="p-5">
          <form className="space-y-4" onSubmit={handleSubmit}>
            <label className="block">
              <span className="mb-2 block text-[12px] font-semibold text-[#475467]">账号</span>
              <div className="flex h-12 items-center gap-3 rounded-[12px] border border-[#dfe4eb] bg-white px-3.5 focus-within:border-[#6f8fbf] focus-within:ring-2 focus-within:ring-[#e9f0fb]">
                <MaterialSymbol name="person" size={20} className="text-[#7a8394]" />
                <input
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  autoComplete="username"
                  placeholder="请输入登录账号"
                  className="min-w-0 flex-1 bg-transparent text-[15px] outline-none placeholder:text-[#a0a7b3]"
                />
              </div>
            </label>

            <label className="block">
              <span className="mb-2 block text-[12px] font-semibold text-[#475467]">密码</span>
              <div className="flex h-12 items-center gap-3 rounded-[12px] border border-[#dfe4eb] bg-white px-3.5 focus-within:border-[#6f8fbf] focus-within:ring-2 focus-within:ring-[#e9f0fb]">
                <MaterialSymbol name="lock" size={20} className="text-[#7a8394]" />
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  placeholder="请输入密码"
                  className="min-w-0 flex-1 bg-transparent text-[15px] outline-none placeholder:text-[#a0a7b3]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  className="grid h-9 w-9 place-items-center rounded-full text-[#7a8394]"
                  aria-label={showPassword ? "隐藏密码" : "显示密码"}
                >
                  <MaterialSymbol name={showPassword ? "visibility_off" : "visibility"} size={20} />
                </button>
              </div>
            </label>

            {error ? (
              <MobileState
                icon="error"
                title="登录未完成"
                text={error}
                tone="danger"
              />
            ) : null}

            <MobileButton type="submit" disabled={busy} className="mt-2 w-full">
              {busy ? (
                <MaterialSymbol name="progress_activity" size={19} className="animate-spin" />
              ) : null}
              {busy ? "正在登录" : "登录"}
            </MobileButton>
          </form>
        </MobileSurface>

        <p className="mt-6 text-center text-[11px] leading-5 text-[#8a93a3]">
          本客户端仅供已开通云车管服务的公司员工使用
        </p>
      </div>
    </main>
  );
}
