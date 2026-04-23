"use client";

import { SignInPage, type SignInPageProps } from "@/shared/ui/SignInPage";

type SignInPageDemoProps = SignInPageProps;

export default function SignInPageDemo(props: SignInPageDemoProps) {
  return <SignInPage {...props} />;
}
