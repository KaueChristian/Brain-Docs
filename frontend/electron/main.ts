import { app, BrowserWindow } from "electron";
import path from "path";
import { registerFileHandlers } from "./ipc/files";
import { registerDirHandlers } from "./ipc/dirs";

app.setName("Brain-Docs");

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
    window.loadFile(path.join(import.meta.dirname, "../dist/index.html"));
  }

  window.menuBarVisible = false;
};

app.whenReady().then(() => {
  registerFileHandlers();
  registerDirHandlers();
  
  createWindow();
});
