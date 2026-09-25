import { app, BrowserWindow, net, protocol } from "electron";
import path from "path";
import { pathToFileURL } from "url";
import { registerFileHandlers } from "./ipc/files";
import { ensureDataDirs, registerDirHandlers } from "./ipc/dirs";

app.setName("Brain-Docs");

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

const createWindow = () => {
  const window = new BrowserWindow({
    width: 1280,
    height: 720,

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
};

app.whenReady().then(async () => {
  registerAppProtocol();
  registerFileHandlers();
  registerDirHandlers();
  await ensureDataDirs();

  createWindow();
});
