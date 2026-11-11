import type { ComponentProps } from "react";
import { AlertTriangle } from "lucide-react";
import { cn } from "cn";
import { Tickmark } from "@/features/home/TrilhaAuditoria";
import { classeSelo, type TomSelo } from "./tomSelo";

export const IconeSelo = ({ tom, className }: { tom: TomSelo; className?: string }) => {
  if (tom === "ok") return <Tickmark className={cn("size-[13px] text-current", className)} />;
  if (tom === "ruim") return <AlertTriangle aria-hidden className={cn("size-[13px] shrink-0", className)} />;
  if (tom === "aviso") return <span aria-hidden className="size-[7px] shrink-0 rounded-full bg-current" />;
  return <span aria-hidden className="size-[9px] shrink-0 rounded-full border border-dashed border-current" />;
};

/** O selo como texto, sem interação. */
export const Selo = ({
  tom,
  className,
  children,
  ...props
}: ComponentProps<"span"> & { tom: TomSelo }) => (
  <span className={cn(classeSelo(tom), className)} {...props}>
    <IconeSelo tom={tom} />
    <span className="rotulo font-medium tracking-[0.12em]">{children}</span>
  </span>
);
