import { app, ipcMain } from "electron";
import { execFileSync, spawn, type ChildProcess } from "child_process";
import fs from "fs";
import path from "path";

/**
 * Ciclo de vida do backend FastAPI. Até aqui o usuário precisava subir o
 * `uvicorn` à mão antes de abrir o app; agora o processo principal faz isso.
 *
 * - `ready`   : o backend responde em /api/status (subido por nós ou já existente);
 * - `starting`: processo lançado, ainda importando o stack de IA (~30 s);
 * - `failed`  : não subiu, ou caiu depois de subir -- `message` diz por quê;
 * - `stopped` : encerrado de propósito (app fechando) ou desligado por variável.
 */
export type BackendState = "starting" | "ready" | "failed" | "stopped";

export interface BackendInfo {
  state: BackendState;
  /** `true` quando o processo é nosso; `false` quando adotamos um já em execução. */
  owned: boolean;
  message?: string;
  logPath?: string;
}

// O frontend fala com esta porta (`API_BASE_URL` em src/services/apiService.ts)
// e o CORS do backend libera as origens do app; mudar a porta exige mudar os dois.
const BACKEND_HOST = "127.0.0.1";
const BACKEND_PORT = 8000;
const STATUS_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/api/status`;

// Importar torch/docTR/chromadb leva ~30 s numa máquina boa; o teto cobre disco
// frio e antivírus varrendo o venv sem deixar um backend travado esperando para sempre.
const READY_TIMEOUT_MS = 180_000;
const POLL_INTERVAL_MS = 1_000;
const LOG_TAIL_LINES = 40;

let child: ChildProcess | null = null;
let quitting = false;
let info: BackendInfo = { state: "stopped", owned: false };
const logTail: string[] = [];

const setInfo = (next: Partial<BackendInfo> & { state: BackendState }) => {
  info = { ...info, message: undefined, ...next };
};

/** Raiz do repositório: `dist-electron/main.js` fica em `frontend/dist-electron`. */
const repoRoot = () => path.resolve(import.meta.dirname, "../..");

const pythonPath = () => {
  if (process.env.BRAIN_DOCS_PYTHON) return process.env.BRAIN_DOCS_PYTHON;
  return process.platform === "win32"
    ? path.join(repoRoot(), "venv", "Scripts", "python.exe")
    : path.join(repoRoot(), "venv", "bin", "python");
};

const logFilePath = () => path.join(app.getPath("userData"), "logs", "backend.log");

/** Só conta como "nosso" quem responde com o formato de /api/status do Brain-Docs. */
const isBrainDocsBackend = async (): Promise<boolean> => {
  try {
    const res = await fetch(STATUS_URL, {
      cache: "no-store",
      signal: AbortSignal.timeout(2_000),
    });
    if (!res.ok) return false;
    const body = (await res.json()) as { llm?: unknown };
    return typeof body.llm === "string";
  } catch {
    return false;
  }
};

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const remember = (chunk: Buffer) => {
  for (const line of chunk.toString("utf-8").split(/\r?\n/)) {
    if (!line.trim()) continue;
    logTail.push(line);
    if (logTail.length > LOG_TAIL_LINES) logTail.shift();
  }
};

/**
 * Porta ocupada tem causa conhecida e acionável, então ganha mensagem própria.
 * Nos demais casos vale a última linha que parece erro (a última linha do log
 * costuma ser só o "Encerrando aplicação..." do desligamento) e, se nenhuma
 * parece, nada é citado: uma linha de acesso qualquer seria ruído enganoso.
 */
const failureDetail = () => {
  const lines = [...logTail].reverse().filter((l) => l.trim());
  if (lines.some((l) => /10048|address already in use|errno 98/i.test(l))) {
    return ` A porta ${BACKEND_PORT} já está em uso por outro programa que não é o Brain-Docs; feche-o e abra o app de novo.`;
  }
  const cause = lines.find((l) => /error|erro|exception|traceback/i.test(l));
  return cause ? ` Causa no log: ${cause.trim()}` : "";
};

/**
 * Mata o processo e os filhos dele. No Windows, `child.kill()` só encerra o
 * processo direto: o que o uvicorn tiver criado (multiprocessing do torch, por
 * exemplo) ficaria órfão segurando a porta -- o mesmo problema que
 * `docs/VALIDATION_PROTOCOL.md` §5 já registra. `taskkill /T` leva a árvore.
 */
const killTree = (proc: ChildProcess) => {
  if (proc.pid === undefined || proc.exitCode !== null) return;
  try {
    if (process.platform === "win32") {
      execFileSync("taskkill", ["/pid", String(proc.pid), "/T", "/F"], {
        stdio: "ignore",
        windowsHide: true,
      });
    } else {
      proc.kill("SIGTERM");
    }
  } catch {
    // taskkill falha se o processo já saiu entre a checagem e a chamada.
  }
};

export const stopBackend = () => {
  quitting = true;
  if (child) killTree(child);
  child = null;
  if (info.state !== "failed") setInfo({ state: "stopped", owned: info.owned });
};

const waitUntilReady = async (proc: ChildProcess) => {
  const deadline = Date.now() + READY_TIMEOUT_MS;

  while (Date.now() < deadline) {
    if (quitting || child !== proc) return;
    if (proc.exitCode !== null) return; // o handler de "exit" já registrou a falha
    if (await isBrainDocsBackend()) {
      setInfo({ state: "ready", owned: true, logPath: logFilePath() });
      return;
    }
    await sleep(POLL_INTERVAL_MS);
  }

  killTree(proc);
  setInfo({
    state: "failed",
    owned: true,
    logPath: logFilePath(),
    message: `O backend não respondeu em ${READY_TIMEOUT_MS / 1000}s.${failureDetail()} Log: ${logFilePath()}`,
  });
};

export const startBackend = async () => {
  if (process.env.BRAIN_DOCS_NO_BACKEND === "true") {
    setInfo({
      state: "stopped",
      owned: false,
      message: "Gerenciamento do backend desligado (BRAIN_DOCS_NO_BACKEND=true).",
    });
    return;
  }

  // Quem desenvolve costuma deixar o `uvicorn --reload` rodando em outro
  // terminal. Se já há um Brain-Docs respondendo, usamos esse e não o matamos.
  if (await isBrainDocsBackend()) {
    setInfo({ state: "ready", owned: false });
    return;
  }

  const python = pythonPath();
  const backendDir = path.join(repoRoot(), "backend");
  if (!fs.existsSync(python)) {
    setInfo({
      state: "failed",
      owned: false,
      message: `Python do backend não encontrado em ${python}. Crie o venv (README, Passo 1) ou defina BRAIN_DOCS_PYTHON.`,
    });
    return;
  }

  logTail.length = 0;
  const logPath = logFilePath();
  fs.mkdirSync(path.dirname(logPath), { recursive: true });
  const logStream = fs.createWriteStream(logPath, { flags: "w" });

  // Sem `--reload` (só serve a desenvolvimento de backend e cria um segundo
  // processo) e em 127.0.0.1: a autenticação foi removida (GOV-2), então
  // escutar em 0.0.0.0 abriria a API para toda a rede local.
  const proc = spawn(
    python,
    ["-m", "uvicorn", "main:app", "--host", BACKEND_HOST, "--port", String(BACKEND_PORT)],
    {
      cwd: backendDir, // os caminhos de dados em core/config.py são relativos a backend/
      env: { ...process.env, PYTHONUNBUFFERED: "1", PYTHONUTF8: "1" },
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  child = proc;
  quitting = false;
  setInfo({ state: "starting", owned: true, logPath });

  for (const stream of [proc.stdout, proc.stderr]) {
    stream?.on("data", (chunk: Buffer) => {
      logStream.write(chunk);
      remember(chunk);
    });
  }

  proc.on("error", (err) => {
    setInfo({
      state: "failed",
      owned: true,
      logPath,
      message: `Não foi possível iniciar o backend: ${err.message}`,
    });
  });

  proc.on("exit", (code, signal) => {
    logStream.end();
    if (child === proc) child = null;
    if (quitting) return;
    setInfo({
      state: "failed",
      owned: true,
      logPath,
      message: `O backend encerrou (${signal ?? `código ${code}`}).${failureDetail()} Log: ${logPath}`,
    });
  });

  await waitUntilReady(proc);
};

export const registerBackendHandlers = () => {
  ipcMain.handle("backend:status", (): BackendInfo => info);
};
