import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, Check, FileDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { formatarResponsavelLaudo, obterInfoArea, usePreferencias } from "@/context/preferenciasContext";
import { Pontos } from "@/features/home/TrilhaAuditoria";
import { fileService } from "@/services/fileService";
import { PapelLaudo } from "./PapelLaudo";
import { nomeArquivoLaudo, numeroConsulta, useRegistro } from "./registro";

/**
 * O laudo de uma consulta, na tela e em PDF. O registro é relido ao abrir
 * (`fresco`): a seção "Integridade" afirma o estado do selo NA EMISSÃO do
 * laudo, então não pode vir de uma leitura antiga.
 */
export const LaudoDialog = ({
  queryId,
  open,
  onOpenChange,
}: {
  queryId: string;
  open: boolean;
  onOpenChange: (aberto: boolean) => void;
}) => (
  <Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent
      showCloseButton={false}
      className="flex max-h-[calc(100vh-2rem)] flex-col gap-0 overflow-hidden p-0 sm:max-w-[874px]"
    >
      <DialogTitle className="sr-only">Laudo da consulta nº {numeroConsulta(queryId)}</DialogTitle>
      {open && <ConteudoLaudo queryId={queryId} />}
    </DialogContent>
  </Dialog>
);

const ConteudoLaudo = ({ queryId }: { queryId: string }) => {
  const { estado } = useRegistro(queryId, { fresco: true });
  const { currentAudit } = useCurrentAudit();
  const { perfilAuditor } = usePreferencias();
  const responsavel = formatarResponsavelLaudo(perfilAuditor);
  const areaAtuacao =
    perfilAuditor.areaAtuacao !== "geral" ? obterInfoArea(perfilAuditor.areaAtuacao).rotulo : undefined;
  const [imprimindo, setImprimindo] = useState(false);
  const [salvoEm, setSalvoEm] = useState<string>();
  const [erroPdf, setErroPdf] = useState<string>();

  const dossie = estado.tipo === "integro" || estado.tipo === "nao_confere" ? estado.dossie : undefined;
  const auditoria = currentAudit?.meta.name;

  // A cópia para impressão entra na página primeiro (portal abaixo); só depois
  // de ela pintar o processo principal imprime. Ver `files:savePdf`.
  useEffect(() => {
    if (!imprimindo || !dossie) return;
    let ativo = true;
    const quadro = requestAnimationFrame(() =>
      requestAnimationFrame(async () => {
        try {
          const resultado = await fileService.savePdf(nomeArquivoLaudo(dossie));
          if (ativo && !resultado.canceled && resultado.filePath) setSalvoEm(resultado.filePath);
        } catch (erro) {
          if (ativo) setErroPdf(`Não foi possível salvar o PDF: ${(erro as Error).message}`);
        } finally {
          if (ativo) setImprimindo(false);
        }
      }),
    );
    return () => {
      ativo = false;
      cancelAnimationFrame(quadro);
    };
  }, [imprimindo, dossie]);

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto bg-background p-10">
        {dossie ? (
          <PapelLaudo
            dossie={dossie}
            auditoria={auditoria}
            responsavel={responsavel}
            areaAtuacao={areaAtuacao}
          />
        ) : estado.tipo === "carregando" ? (
          <p className="flex items-center justify-center gap-3 py-24">
            <Pontos />
            <span className="rotulo tracking-[0.1em] text-muted-foreground">Lendo o registro da consulta…</span>
          </p>
        ) : (
          <p
            role="alert"
            className="mx-auto flex max-w-lg items-start gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-5 py-4 text-[15px] leading-snug"
          >
            <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-destructive" />
            <span>
              {estado.tipo === "nao_encontrado"
                ? "O registro desta consulta não está neste computador: sem ele não há laudo."
                : `O laudo não pôde ser gerado agora. ${estado.tipo === "indisponivel" ? estado.motivo : ""}`}
            </span>
          </p>
        )}
      </div>

      <footer className="flex items-center gap-2.5 border-t bg-popover px-6 py-4">
        <p className="min-w-0 flex-1 text-[12.5px] leading-snug text-muted-foreground" aria-live="polite">
          {erroPdf ? (
            <span className="text-destructive">{erroPdf}</span>
          ) : salvoEm ? (
            <span className="flex items-center gap-1.5">
              <Check aria-hidden className="size-3.5 shrink-0 text-primary" />
              <span className="truncate" title={salvoEm}>
                Salvo em {salvoEm}
              </span>
            </span>
          ) : (
            "Gerado a partir do registro gravado; o registro não é alterado."
          )}
        </p>
        <DialogClose render={<Button variant="outline" className="h-[34px] px-4 text-[15px] font-normal" />}>
          Fechar
        </DialogClose>
        <Button
          type="button"
          disabled={!dossie || imprimindo}
          onClick={() => {
            setErroPdf(undefined);
            setSalvoEm(undefined);
            setImprimindo(true);
          }}
          className="h-[34px] px-4 text-[15px] font-normal"
        >
          <FileDown />
          {imprimindo ? "Salvando…" : "Salvar PDF"}
        </Button>
      </footer>

      {/* A folha que vai para o PDF: fora da árvore do diálogo, sempre no tema
          claro (papel), visível só na impressão (`@media print` em App.css). */}
      {imprimindo &&
        dossie &&
        createPortal(
          <div className="laudo-impressao tema-claro">
            <PapelLaudo
              dossie={dossie}
              auditoria={auditoria}
              responsavel={responsavel}
              areaAtuacao={areaAtuacao}
              impressao
            />
          </div>,
          document.body,
        )}
    </>
  );
};
