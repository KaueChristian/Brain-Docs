import logo from "@/assets/logo_lineart_white.png";
import { cn } from "cn";

/**
 * O logotipo (cérebro sobre documento). O arquivo é traço branco sobre fundo
 * transparente, então ele entra como máscara: a cor vem do texto do contexto
 * (`text-marca`, que é a tinta do texto no tema claro e um verde-gelo no escuro;
 * ou qualquer `text-*` passado), sem precisar de uma versão do arquivo para cada
 * fundo.
 */
export const Marca = ({ className }: { className?: string }) => (
  <span
    aria-hidden
    className={cn("inline-block shrink-0 size-8 bg-current text-marca", className)}
    style={{
      maskImage: `url(${logo})`,
      WebkitMaskImage: `url(${logo})`,
      maskRepeat: "no-repeat",
      WebkitMaskRepeat: "no-repeat",
      maskPosition: "center",
      WebkitMaskPosition: "center",
      maskSize: "contain",
      WebkitMaskSize: "contain",
    }}
  />
);
