import logo from "@/assets/logo_lineart_white.png";
import { cn } from "@/utils/ComponentsUtils";

/** O logotipo (traço branco) sobre a placa verde-razão. */
export const Marca = ({ className }: { className?: string }) => (
  <span
    aria-hidden
    className={cn(
      "grid place-items-center shrink-0 size-8 rounded-[10px] bg-theme",
      "shadow-[inset_0_1px_0_rgb(255_255_255/0.16),0_1px_2px_rgb(7_86_63/0.4)]",
      className,
    )}
  >
    <img src={logo} alt="" className="size-[62%] select-none" draggable={false} />
  </span>
);
