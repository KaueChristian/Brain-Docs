import { app, BrowserWindow, nativeTheme, net, protocol } from "electron";
import path from "path";
import { pathToFileURL } from "url";
import { registerFileHandlers } from "./ipc/files";
import { ensureDataDirs, registerDirHandlers } from "./ipc/dirs";
import { registerBackendHandlers, startBackend, stopBackend } from "./backend";
import { registrarZoom } from "./zoom";

app.setName("Brain-Docs");
// No Windows, sem um AppUserModelID próprio a barra de tarefas agrupa a janela
// sob o "Electron" genérico e pode ignorar o ícone dela.
app.setAppUserModelId("br.com.braindocs.app");

// BUG-UI-2: com `loadFile` a página roda em file:// e o navegador manda
// `Origin: null`, que o CORS do backend recusa -- o app empacotado não
// conseguia chamar a API. Um esquema próprio dá à interface uma origem estável
// (`app://brain-docs`), liberada explicitamente em backend/main.py.
const APP_SCHEME = "app";
const APP_HOST = "brain-docs";

protocol.registerSchemesAsPrivileged([
  {
    scheme: APP_SCHEME,
    privileges: { standard: true, secure: true, supportFetchAPI: true },
  },
]);

const registerAppProtocol = () => {
  const distDir = path.join(import.meta.dirname, "../dist");

  protocol.handle(APP_SCHEME, (request) => {
    const { host, pathname } = new URL(request.url);
    const filePath = path.normalize(
      path.join(distDir, decodeURIComponent(pathname === "/" ? "/index.html" : pathname)),
    );

    // Só serve arquivos de dentro do build.
    if (host !== APP_HOST || !filePath.startsWith(distDir + path.sep)) {
      return new Response("Not found", { status: 404 });
    }
    return net.fetch(pathToFileURL(filePath).toString());
  });
};

// Ícone do aplicativo (janela, barra de tarefas, Alt+Tab). Gerado por
// `scripts/gerar_icone.py` a partir da logo; mora em `build/`, que o
// electron-builder também lê quando o instalador existir.
const iconPath = () =>
  path.join(import.meta.dirname, "../build", process.platform === "win32" ? "icon.ico" : "icon.png");

const createWindow = () => {
  const window = new BrowserWindow({
    width: 1280,
    height: 720,
    icon: iconPath(),
    // Cor da janela antes de a página pintar: sem isso o tema escuro abre com
    // um clarão branco. Aproxima o fundo do tema que a interface vai escolher
    // (a escolha do usuário fica no localStorage do renderer, que o processo
    // principal não lê; o fallback é o tema do sistema).
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#212322" : "#f2f2f2",

    webPreferences: {
      preload: path.join(import.meta.dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (process.env.ELECTRON_DEV == "true") {
    window.loadURL("http://localhost:5173");
  } else {
    window.loadURL(`${APP_SCHEME}://${APP_HOST}/index.html`);
  }

  window.menuBarVisible = false;
  registrarZoom(window);
};

// Encerra o uvicorn (e a árvore de processos dele) junto com o app. `quit` cobre
// o fechamento normal; `exit` é a rede de proteção para saídas que o pulam.
app.on("before-quit", stopBackend);
process.on("exit", stopBackend);

app.whenReady().then(async () => {
  registerAppProtocol();
  registerFileHandlers();
  registerDirHandlers();
  registerBackendHandlers();
  await ensureDataDirs();

  // Sem `await`: o backend leva ~30 s para importar o stack de IA e a janela
  // não precisa esperar -- a tela mostra "Iniciando" e passa a "Online" sozinha.
  void startBackend();
  createWindow();
});
