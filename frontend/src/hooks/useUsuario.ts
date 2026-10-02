import { useEffect, useState } from "react";
import { auditService } from "@/services/auditService";

const PADRAO = "inspector_401";

// Uma leitura de disco por execução, não uma por mensagem do usuário.
let leitura: Promise<string> | undefined;

const lerUsuario = () =>
  (leitura ??= auditService
    .getUsername()
    .then((nome) => nome || PADRAO)
    .catch(() => PADRAO));

/** Nome do usuário local (o que assina cada pergunta), de `general.json`. */
export const useUsuario = (): string => {
  const [usuario, setUsuario] = useState(PADRAO);

  useEffect(() => {
    let ativo = true;
    lerUsuario().then((nome) => ativo && setUsuario(nome));
    return () => {
      ativo = false;
    };
  }, []);

  return usuario;
};
