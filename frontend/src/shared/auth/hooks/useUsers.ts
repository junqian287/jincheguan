"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { updatePassword, updateProfile } from "@/shared/auth/api/auth";
import {
  createUser,
  fetchUsers,
  resetUserPassword,
  updateUser,
} from "@/shared/auth/api/users";
import type {
  PasswordUpdatePayload,
  ProfileUpdatePayload,
  ResetPasswordPayload,
  UserCreatePayload,
  UserUpdatePayload,
} from "@/shared/auth/types/user";

export const USERS_KEY = "users";

export function useUsers(search?: string, enabled = true) {
  return useQuery({
    queryKey: [USERS_KEY, search ?? ""],
    queryFn: () => fetchUsers(search),
    enabled,
  });
}

function useInvalidateUserQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [USERS_KEY] });
  };
}

export function useCreateUser() {
  const invalidate = useInvalidateUserQueries();
  return useMutation({
    mutationFn: (payload: UserCreatePayload) => createUser(payload),
    onSuccess: () => {
      invalidate();
      toast.success("账号已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateUser() {
  const invalidate = useInvalidateUserQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: UserUpdatePayload }) =>
      updateUser(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("账号已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useResetUserPassword() {
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ResetPasswordPayload }) =>
      resetUserPassword(id, payload),
    onSuccess: () => toast.success("密码已重置"),
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateProfile() {
  const invalidate = useInvalidateUserQueries();
  return useMutation({
    mutationFn: (payload: ProfileUpdatePayload) => updateProfile(payload),
    onSuccess: () => {
      invalidate();
      toast.success("个人资料已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateOwnPassword() {
  return useMutation({
    mutationFn: (payload: PasswordUpdatePayload) => updatePassword(payload),
    onSuccess: () => toast.success("密码已更新"),
    onError: (err: Error) => toast.error(err.message),
  });
}
