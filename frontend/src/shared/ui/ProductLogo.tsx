import Image from "next/image";
import { cn } from "@/shared/lib/utils";

export const PRODUCT_LOGO_SRC = "/brand/yuncheguan-logo.png";
export const PRODUCT_LOGO_MARK_SRC = "/brand/yuncheguan-logo-mark.png";
export const PRODUCT_NAME = "云车管";

interface ProductLogoProps {
  alt?: string;
  className?: string;
  mark?: boolean;
  priority?: boolean;
}

export function ProductLogo({
  alt = PRODUCT_NAME,
  className,
  mark = false,
  priority = false,
}: ProductLogoProps) {
  return (
    <Image
      src={mark ? PRODUCT_LOGO_MARK_SRC : PRODUCT_LOGO_SRC}
      alt={alt}
      width={mark ? 512 : 1024}
      height={mark ? 512 : 1024}
      priority={priority}
      className={cn("object-contain", className)}
    />
  );
}
