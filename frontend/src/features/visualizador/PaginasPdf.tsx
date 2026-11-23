import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import type { PDFDocumentProxy } from "pdfjs-dist";
import workerPdfjs from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "react-pdf/dist/Page/TextLayer.css";
import { FileX2, ShieldAlert, TriangleAlert } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { usePerfilAcesso } from "@/context/perfilAcessoContext";
import { Pontos } from "@/features/home/TrilhaAuditoria";
import { API_BASE_URL, apiService } from "@/services/apiService";
import { MarcasDaPagina, type FaixasDaPagina } from "./MarcasPagina";
import { faixasPorPagina, inicioDaMarcacao, type Marcacao } from "./marcacoes";

/*
 * O pdf.js desenha o PDF no próprio navegador (canvas + camada de texto), e o
 * destaque é HTML por cima da página — por isso ele acompanha zoom e largura sem
 * redesenhar nada. O worker e os arquivos auxiliares vêm do build do app
 * (`vite.config.ts`), nunca de CDN. O worker precisa ser configurado neste
 * módulo, o mesmo que usa `<Document>` (README do react-pdf).
 */
pdfjs.GlobalWorkerOptions.workerSrc = workerPdfjs;

/** Endereço absoluto: quem busca estes arquivos é o worker, que resolveria um caminho relativo a partir de si. */
const recursoPdfjs = (pasta: string) => new URL(`pdfjs/${pasta}/`, document.baseURI).href;

/** Fora do componente: é comparado por identidade, e um objeto novo recarregaria o documento. */
const OPCOES_PDFJS = {
  cMapUrl: recursoPdfjs("cmaps"),
  standardFontDataUrl: recursoPdfjs("standard_fonts"),
  wasmUrl: recursoPdfjs("wasm"),
  iccUrl: recursoPdfjs("iccs"),
};

/** Respiro em volta das páginas e entre elas (px). O cálculo das posições usa os mesmos números. */
const MARGEM = 24;
const ESPACO = 16;
const LARGURA_MINIMA = 200;
/**
 * A linha de leitura, em fração da altura da vista: é onde o trecho citado fica
 * ao abrir (sobra espaço para a nota abaixo dele), o ponto que zoom e mudança de
 * largura mantêm parado, e a página que o cabeçalho diz estar à vista.
 */
const LINHA_DE_LEITURA = 0.22;
/** Rolagem animada só para perto: atravessar dezenas de páginas animando desenharia todas pelo caminho. */
const TELAS_DE_ROLAGEM_SUAVE = 2.5;

/** Tamanho da página em pontos do PDF, já com a rotação aplicada. */
interface Dimensao {
  largura: number;
  altura: number;
}

/** A página como ela fica na tela: tamanho em px e distância do topo da rolagem. */
interface PaginaNaTela extends Dimensao {
  topo: number;
}

type Falha = { tipo: "ausente" } | { tipo: "protegido" } | { tipo: "acesso_negado" } | { tipo: "erro"; detalhe: string };

const classificar = (erro: Error): Falha => {
  const { status, missing } = erro as { status?: number; missing?: boolean };
  if (status === 403) return { tipo: "acesso_negado" };
  if (missing || status === 404) return { tipo: "ausente" };
  return { tipo: "erro", detalhe: erro.message };
};

/** Índice da página que contém a altura `y` da rolagem (a última que começa antes dela). */
const paginaEm = (paginas: PaginaNaTela[], y: number) => {
  let inicio = 0;
  let fim = paginas.length - 1;
  while (inicio < fim) {
    const meio = Math.ceil((inicio + fim) / 2);
    if (paginas[meio].topo <= y) inicio = meio;
    else fim = meio - 1;
  }
  return inicio;
};

const reduzirMovimento = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * As páginas do documento em rolagem contínua, com as marcações do parecer por
 * cima.
 *
 * Só as páginas perto da vista são desenhadas; as demais são folhas em branco do
 * tamanho certo (os tamanhos são lidos de uma vez ao abrir), então a barra de
 * rolagem e o salto até a página citada valem desde o início, mesmo num
 * documento de centenas de páginas.
 *
 * `pedido` muda a cada vez que alguém manda o leitor a um lugar (uma citação, a
 * lista de documentos): ele rola até o trecho em foco — ou até `pagina`, quando
 * não há trecho a destacar. Fora isso a posição é do leitor: zoom e mudança de
 * largura mantêm no lugar o que estava sendo lido.
 */
export const PaginasPdf = ({
  arquivo,
  marcacoes,
  ativa,
  pagina,
  pedido,
  zoom,
  notaAberta,
  onSelecionar,
  onFecharNota,
  onPaginas,
}: {
  arquivo: string;
  marcacoes: Marcacao[];
  /** A marcação em foco, se for deste arquivo. */
  ativa?: Marcacao;
  pagina?: number;
  pedido: number;
  /** 1 = a página mais larga ocupa a largura do painel. */
  zoom: number;
  notaAberta: boolean;
  onSelecionar: (id: string) => void;
  onFecharNota: () => void;
  /** A página que está à vista e o total, para o cabeçalho do leitor. */
  onPaginas: (atual: number, total: number) => void;
}) => {
  const { perfil } = usePerfilAcesso();
  const [dimensoes, setDimensoes] = useState<Dimensao[]>();
  const [falhaEstado, setFalhaEstado] = useState<{ perfil: string; erro: Falha }>();
  const falha = falhaEstado?.perfil === perfil ? falhaEstado.erro : undefined;
  const setFalha = useCallback((erro: Falha | undefined) => {
    setFalhaEstado(erro ? { perfil, erro } : undefined);
  }, [perfil]);
  const [tentativa, setTentativa] = useState(0);
  const [painel, setPainel] = useState({ largura: 0, altura: 0 });
  // Páginas a desenhar: a vista e uma tela de folga para cada lado.
  const [janela, setJanela] = useState<[number, number]>([0, 0]);

  const rolagemRef = useRef<HTMLDivElement>(null);
  const documentoRef = useRef<PDFDocumentProxy>(undefined);
  const pedidoAtendido = useRef<number>(undefined);
  // O ponto do documento que está na linha de leitura, para devolvê-lo ao mesmo
  // lugar da vista quando as páginas ou a vista mudam de tamanho.
  const ancora = useRef({ indice: 0, fracao: 0, centroX: 0.5 });
  const quadro = useRef<number>(undefined);
  // O tamanho da vista que o layout já levou em conta. Enquanto o tamanho real
  // for outro, há uma mudança a caminho (ver `lerPosicao`).
  const medido = useRef({ largura: 0, altura: 0 });
  // A última rolagem feita pelo próprio leitor (ir ao trecho, restaurar a
  // leitura). `suave`: animação em curso, até o `scrollend`.
  const rolagemPropria = useRef<{ alvo: number; suave: boolean }>(undefined);

  // Tamanho útil do painel. As mudanças são agrupadas: enquanto a barra lateral
  // (ou o próprio leitor) abre, a largura muda a cada quadro, e redesenhar o PDF
  // em cada uma delas piscaria a página inteira.
  useEffect(() => {
    const el = rolagemRef.current;
    if (!el) return;
    let espera: number | undefined;
    const medir = () => {
      const novo = { largura: el.clientWidth, altura: el.clientHeight };
      if (novo.largura === medido.current.largura && novo.altura === medido.current.altura) return;
      medido.current = novo;
      setPainel(novo);
    };
    medir();
    const observador = new ResizeObserver(() => {
      window.clearTimeout(espera);
      espera = window.setTimeout(medir, 90);
    });
    observador.observe(el);
    return () => {
      window.clearTimeout(espera);
      observador.disconnect();
    };
  }, [falha]);

  useEffect(
    () => () => {
      documentoRef.current = undefined;
      if (quadro.current !== undefined) cancelAnimationFrame(quadro.current);
    },
    [],
  );

  const aoCarregar = useCallback(async (pdf: PDFDocumentProxy) => {
    documentoRef.current = pdf;
    try {
      const lidas = await Promise.all(
        Array.from({ length: pdf.numPages }, async (_, i) => {
          const { width, height } = (await pdf.getPage(i + 1)).getViewport({ scale: 1 });
          return { largura: width, altura: height };
        }),
      );
      // O documento pode ter sido trocado (ou o leitor fechado) enquanto as páginas eram lidas.
      if (documentoRef.current === pdf) setDimensoes(lidas);
    } catch (erro) {
      if (documentoRef.current === pdf) setFalha({ tipo: "erro", detalhe: (erro as Error).message });
    }
  }, [setFalha]);

  const larguraPainel = painel.largura;
  const layout = useMemo(() => {
    if (!dimensoes || dimensoes.length === 0 || !larguraPainel) return undefined;
    const base = Math.max(LARGURA_MINIMA, larguraPainel - 2 * MARGEM) * zoom;
    const maiorLargura = dimensoes.reduce((maior, d) => Math.max(maior, d.largura), 0);

    let topo = MARGEM;
    const paginas: PaginaNaTela[] = dimensoes.map((d) => {
      const largura = Math.round((base * d.largura) / maiorLargura);
      const altura = Math.round((largura * d.altura) / d.largura);
      const naTela = { largura, altura, topo };
      topo += altura + ESPACO;
      return naTela;
    });
    return paginas;
  }, [dimensoes, larguraPainel, zoom]);

  const faixas = useMemo(() => faixasPorPagina(marcacoes, arquivo), [marcacoes, arquivo]);

  /**
   * Recalcula as páginas a desenhar e a página à vista e, se quem rolou foi o
   * usuário, a âncora da leitura.
   *
   * A âncora é a INTENÇÃO de leitura, não a última posição da barra: só a rolagem
   * do usuário e um pedido novo a mudam. Não a mudam a rolagem que o próprio
   * leitor faz (ir ao trecho, restaurar a leitura) nem a que o navegador faz
   * sozinho enquanto uma mudança de tamanho ainda não chegou ao layout (ele corta
   * o `scrollTop` quando a vista cresce além do conteúdo). Medido ao vivo: essa
   * posição cortada virava a âncora, e o trecho escorregava de 22% para até 57%
   * da altura a cada mudança. A mudança pendente é reconhecida pelo tamanho, e
   * não por um aviso do `ResizeObserver`: o evento de rolagem do corte pode chegar
   * antes do aviso, no mesmo quadro (visto nos logs).
   */
  const lerPosicao = useCallback(() => {
    const el = rolagemRef.current;
    if (!el || !layout) return;
    const topo = el.scrollTop;
    const alto = el.clientHeight;

    const primeira = paginaEm(layout, topo - alto);
    const ultima = paginaEm(layout, topo + 2 * alto);
    setJanela((j) => (j[0] === primeira && j[1] === ultima ? j : [primeira, ultima]));

    const linha = topo + alto * LINHA_DE_LEITURA;
    const indice = paginaEm(layout, linha);
    // No fim da rolagem a linha de leitura pode não alcançar a última página, que já está toda à vista.
    const noFim = topo + alto >= el.scrollHeight - 2;
    onPaginas(noFim ? layout.length : indice + 1, layout.length);

    const tamanhoPendente = el.clientWidth !== medido.current.largura || alto !== medido.current.altura;
    const propria = rolagemPropria.current;
    if (tamanhoPendente || propria?.suave || (propria && Math.abs(topo - propria.alvo) < 1)) return;
    rolagemPropria.current = undefined;
    ancora.current = {
      indice,
      fracao: (linha - layout[indice].topo) / layout[indice].altura,
      centroX: el.scrollWidth > 0 ? (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth : 0.5,
    };
  }, [layout, onPaginas]);

  const aoRolar = () => {
    if (quadro.current !== undefined) return;
    quadro.current = requestAnimationFrame(() => {
      quadro.current = undefined;
      lerPosicao();
    });
  };

  // Fim da rolagem animada até um trecho: dali em diante, qualquer mudança de
  // posição é do usuário.
  useEffect(() => {
    const el = rolagemRef.current;
    if (!el) return;
    const aoTerminar = () => {
      if (rolagemPropria.current?.suave) rolagemPropria.current = { alvo: el.scrollTop, suave: false };
    };
    el.addEventListener("scrollend", aoTerminar);
    return () => el.removeEventListener("scrollend", aoTerminar);
  }, [falha]);

  // Um pedido novo leva ao trecho em foco; sem pedido novo, o que mudou foi o
  // tamanho das páginas ou da vista (zoom, janela, barra lateral), e o ponto que
  // estava na linha de leitura volta para ela.
  useLayoutEffect(() => {
    const el = rolagemRef.current;
    if (!el || !layout) return;
    const linhaDeLeitura = el.clientHeight * LINHA_DE_LEITURA;

    if (pedidoAtendido.current !== pedido) {
      const acabouDeAbrir = pedidoAtendido.current === undefined;
      pedidoAtendido.current = pedido;

      const inicio = ativa ? inicioDaMarcacao(ativa) : undefined;
      const indice = Math.min(Math.max((inicio?.pagina ?? ativa?.pagina ?? pagina ?? 1) - 1, 0), layout.length - 1);
      const folha = layout[indice];
      // Com trecho: ele fica na linha de leitura. Sem trecho: o topo da página.
      const alvo = Math.max(0, inicio ? folha.topo + inicio.y0 * folha.altura - linhaDeLeitura : folha.topo - MARGEM / 2);
      // Página mais larga que o painel (zoom): traz o começo do trecho para a vista.
      const esquerda = inicio && folha.largura > el.clientWidth ? Math.max(0, inicio.x0 * folha.largura - MARGEM) : el.scrollLeft;

      // A leitura passa a ser o trecho pedido, mesmo que a rolagem não consiga
      // pô-lo na linha de leitura (um trecho no fim do documento).
      const pontoLido = inicio
        ? { indice, fracao: inicio.y0 }
        : (() => {
            const i = paginaEm(layout, alvo + linhaDeLeitura);
            return { indice: i, fracao: (alvo + linhaDeLeitura - layout[i].topo) / layout[i].altura };
          })();
      ancora.current = { ...pontoLido, centroX: (esquerda + el.clientWidth / 2) / Math.max(1, el.scrollWidth) };

      const distancia = Math.abs(alvo - el.scrollTop);
      const suave = !acabouDeAbrir && distancia > 1 && distancia < el.clientHeight * TELAS_DE_ROLAGEM_SUAVE && !reduzirMovimento();
      el.scrollTo({ top: alvo, left: esquerda, behavior: suave ? "smooth" : "auto" });
      rolagemPropria.current = suave
        ? { alvo: Math.min(alvo, el.scrollHeight - el.clientHeight), suave: true }
        : { alvo: el.scrollTop, suave: false };
    } else {
      const { indice, fracao, centroX } = ancora.current;
      const folha = layout[Math.min(indice, layout.length - 1)];
      el.scrollTop = folha.topo + fracao * folha.altura - linhaDeLeitura;
      el.scrollLeft = centroX * el.scrollWidth - el.clientWidth / 2;
      // O que o navegador aceitou: se cortou (vista mais alta que o resto do
      // documento), a âncora continua a mesma para a próxima mudança de tamanho.
      rolagemPropria.current = { alvo: el.scrollTop, suave: false };
    }
    lerPosicao();
    // `ativa` e `pagina` só importam no instante do pedido: é `pedido` que diz "vá até lá".
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout, painel.altura, pedido]);

  if (falha) {
    return (
      <LeitorIndisponivel
        falha={falha}
        arquivo={arquivo}
        onTentarDeNovo={() => {
          setFalha(undefined);
          setDimensoes(undefined);
          setTentativa((t) => t + 1);
        }}
      />
    );
  }

  return (
    <div
      ref={rolagemRef}
      onScroll={aoRolar}
      // O foco pelo teclado deixa rolar com as setas, Page Up/Down, Home e End.
      tabIndex={0}
      aria-label={`Páginas de ${arquivo}`}
      className="relative h-full overflow-auto outline-none [scrollbar-gutter:stable]"
    >
      <Document
        key={`${tentativa}-${perfil}`}
        file={apiService.urlDoDocumento(arquivo, perfil)}
        options={OPCOES_PDFJS}
        suspense={false}
        onLoadSuccess={aoCarregar}
        onLoadError={(erro) => setFalha(classificar(erro))}
        // O acervo indexado não tem PDF com senha (a ingestão não o leria); se
        // aparecer um, o leitor diz isso em vez de abrir o `prompt` do navegador.
        onPassword={() => setFalha({ tipo: "protegido" })}
        loading=""
        error=""
        noData=""
        className="mx-auto flex w-max min-w-full flex-col items-center"
      >
        {layout && (
          <div className="flex flex-col items-center" style={{ padding: MARGEM, gap: ESPACO }}>
            {layout.map((folha, i) => (
              <PaginaPdf
                key={i}
                numero={i + 1}
                largura={folha.largura}
                altura={folha.altura}
                desenhar={i >= janela[0] && i <= janela[1]}
                faixas={faixas.get(i + 1)}
                ativa={ativa}
                pedido={pedido}
                notaAberta={notaAberta}
                onSelecionar={onSelecionar}
                onFecharNota={onFecharNota}
              />
            ))}
          </div>
        )}
      </Document>

      {!layout && (
        <p role="status" className="absolute inset-0 flex items-center justify-center gap-3">
          <Pontos />
          <span className="rotulo tracking-[0.1em] texto-varredura font-medium">Abrindo o documento…</span>
        </p>
      )}
    </div>
  );
};

/**
 * Uma página. O papel é sempre claro (`.tema-claro`), nos dois temas: é o
 * documento como ele é, e o destaque e a nota foram pensados sobre papel branco.
 * `memo`: a rolagem atualiza o leitor a cada quadro, e só as páginas que entram
 * ou saem da vista precisam renderizar de novo.
 */
const PaginaPdf = memo(function PaginaPdf({
  numero,
  largura,
  altura,
  desenhar,
  faixas,
  ativa,
  pedido,
  notaAberta,
  onSelecionar,
  onFecharNota,
}: {
  numero: number;
  largura: number;
  altura: number;
  desenhar: boolean;
  faixas?: FaixasDaPagina;
  ativa?: Marcacao;
  pedido: number;
  notaAberta: boolean;
  onSelecionar: (id: string) => void;
  onFecharNota: () => void;
}) {
  const tamanho: CSSProperties = { width: largura, height: altura };

  return (
    <div
      data-pagina={numero}
      style={tamanho}
      className="tema-claro relative shrink-0 bg-white shadow-[0_1px_3px_rgb(0_0_0/0.14)] ring-1 ring-black/[0.08]"
    >
      {desenhar && (
        <Page
          pageNumber={numero}
          width={largura}
          // Sem a camada de anotações: um link dentro do PDF navegaria a janela do app para fora dele.
          renderAnnotationLayer={false}
          loading=""
          noData=""
          error={<PaginaComFalha />}
        />
      )}
      {faixas && (
        <MarcasDaPagina
          faixas={faixas}
          ativa={ativa}
          pedido={pedido}
          notaAberta={notaAberta}
          onSelecionar={onSelecionar}
          onFecharNota={onFecharNota}
        />
      )}
    </div>
  );
});

const PaginaComFalha = () => (
  <p className="absolute inset-0 flex items-center justify-center px-6 text-center text-[13px] text-muted-foreground">
    Não foi possível desenhar esta página.
  </p>
);

const TEXTO_DA_FALHA: Record<Falha["tipo"], { titulo: string; explicacao: string }> = {
  ausente: {
    titulo: "Este documento não está mais no acervo",
    explicacao:
      "Ele pode ter sido removido, ou reimportado com outro nome. O leitor só abre a cópia que foi indexada, que é a que o parecer cita.",
  },
  protegido: {
    titulo: "Documento protegido por senha",
    explicacao: "O leitor não abre PDF com senha. Importe uma cópia sem proteção para conferir as citações.",
  },
  acesso_negado: {
    titulo: "Acesso restrito pelo perfil atual",
    explicacao:
      "A classificação RBAC deste documento está acima do perfil de acesso ativo. Altere o perfil no painel de governança para visualizá-lo.",
  },
  erro: {
    titulo: "Não foi possível abrir o documento",
    explicacao: `Confira se o backend está no ar em ${API_BASE_URL} e tente de novo.`,
  },
};

const LeitorIndisponivel = ({
  falha,
  arquivo,
  onTentarDeNovo,
}: {
  falha: Falha;
  arquivo: string;
  onTentarDeNovo: () => void;
}) => {
  const { titulo, explicacao } = TEXTO_DA_FALHA[falha.tipo];
  const Icone =
    falha.tipo === "erro" ? TriangleAlert : falha.tipo === "acesso_negado" ? ShieldAlert : FileX2;

  return (
    <div role="alert" className="flex h-full flex-col items-center justify-center gap-3 px-8 text-center animate-surgir">
      <Icone
        aria-hidden
        className={cn(
          "size-6",
          falha.tipo === "erro"
            ? "text-destructive"
            : falha.tipo === "acesso_negado"
              ? "text-achado"
              : "text-muted-foreground",
        )}
        strokeWidth={1.5}
      />
      <p className="font-heading text-[23px] leading-tight font-medium">{titulo}</p>
      <p className="max-w-[46ch] text-[14.5px] leading-normal text-muted-foreground">{explicacao}</p>
      <p className="max-w-full truncate font-mono text-[11.5px] text-muted-foreground" title={arquivo}>
        {arquivo}
      </p>
      {falha.tipo === "erro" && (
        <>
          <p className="max-w-[60ch] font-mono text-[11px] leading-snug break-words text-muted-foreground/80">{falha.detalhe}</p>
          <Button variant="outline" size="sm" onClick={onTentarDeNovo} className="mt-1">
            Tentar de novo
          </Button>
        </>
      )}
    </div>
  );
};
