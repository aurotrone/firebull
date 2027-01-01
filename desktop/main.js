// Desktop window for the web UI. FIREBULL_URL="https://host/?t=TOKEN" npm start
const { app, BrowserWindow, session } = require('electron');
const url = process.env.FIREBULL_URL || 'http://127.0.0.1:3220';
app.whenReady().then(() => {
  session.defaultSession.setPermissionRequestHandler((wc, permission, allow) =>
    allow(permission === 'media' && wc.getURL().startsWith(new URL(url).origin)));
  new BrowserWindow({ width: 1100, height: 750 }).loadURL(url);
});
app.on('window-all-closed', () => app.quit());
