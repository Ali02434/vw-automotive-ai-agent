const vscode = require('vscode');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');
const { randomBytes } = require('node:crypto');

const run = promisify(execFile);

async function workspace() {
    const folders = vscode.workspace.workspaceFolders || [];
    const candidates = [];
    for (const folder of folders) {
        try {
            await vscode.workspace.fs.stat(vscode.Uri.joinPath(folder.uri, 'agent', 'duplicates.py'));
            candidates.push(folder);
        } catch { /* Other workspace roots do not contain this project. */ }
    }
    if (!candidates.length) throw new Error('Öffne den Projektordner des VW Automotive AI Agent.');
    if (candidates.length === 1) return candidates[0];
    const selection = await vscode.window.showQuickPick(candidates.map(folder => ({
        label: folder.name, description: folder.uri.fsPath, folder
    })), { placeHolder: 'Projekt für die Duplikatprüfung auswählen' });
    return selection?.folder;
}

async function python(folder) {
    const extension = vscode.extensions.getExtension('ms-python.python');
    if (!extension) throw new Error('Installiere die VS-Code-Erweiterung „Python“ und wähle einen Interpreter.');
    const { environments } = await extension.activate();
    const active = environments.getActiveEnvironmentPath(folder.uri);
    const resolved = await environments.resolveEnvironment(active);
    const executable = resolved?.executable?.uri?.fsPath;
    if (!executable) throw new Error('Wähle zuerst „Python: Interpreter auswählen“.');
    return executable;
}

async function call(executable, cwd, ...args) {
    try {
        const { stdout } = await run(executable, ['-m', 'agent.duplicates', ...args], {
            cwd, timeout: 15000, maxBuffer: 8 * 1024 * 1024, windowsHide: true
        });
        return JSON.parse(stdout);
    } catch (error) {
        if (error.code === 'ENOENT') throw new Error('Der ausgewählte Python-Interpreter wurde nicht gefunden.');
        let message;
        try { message = JSON.parse(error.stderr).error; } catch { /* Python may fail before the CLI starts. */ }
        if (message?.includes('database is locked')) {
            throw new Error('Die Datenbank ist belegt. Warte kurz und versuche es erneut.');
        }
        if (error.stderr?.includes('ModuleNotFoundError')) {
            throw new Error('Installiere requirements.txt im ausgewählten Python-Interpreter.');
        }
        throw new Error(message || 'Die Duplikatprüfung konnte nicht ausgeführt werden.');
    }
}

function escape(value) {
    return String(value ?? 'Keine Angabe').replace(/[&<>"']/g, character => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    })[character]);
}

function content(detail) {
    const nonce = randomBytes(16).toString('hex');
    const offer = (item, evidence) => `<article>
        <h2>${escape(item.name)}</h2>
        <p>${escape(item.quelle)} · ${escape(item.kategorie)}</p>
        <p><strong>Preis</strong> ${escape(item.preis)}${item.preis == null ? '' : ' EUR'}</p>
        <p>${escape(item.beschreibung)}</p>
        <p><strong>Beleg</strong> ${escape(evidence || null)}</p>
        <button data-source="${item.id}">Shop-Angebot öffnen</button>
    </article>`;
    const ranges = detail.prices.map(price =>
        `${escape(price.min ?? 'offen')} bis ${escape(price.max ?? 'offen')} EUR${price.unit ? ' pro ' + escape(price.unit) : ''}`
    ).join(', ');
    const [left, right] = detail.pair.map(id => detail.offers.find(item => item.id === id));
    return `<!doctype html><html lang="de"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'">
    <style nonce="${nonce}">
      body {max-width: 1000px; margin: 0 auto; padding: 1.5rem; color: var(--vscode-editor-foreground);}
      .comparison {display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%, 260px),1fr)); gap: 1rem;}
      article {padding: 1rem; border: 1px solid var(--vscode-panel-border); overflow-wrap: anywhere;}
      button {margin: .25rem .4rem .25rem 0; padding: .5rem .75rem; border: 1px solid transparent;
              background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground);}
      button[data-action="confirm"] {background: var(--vscode-button-background); color: var(--vscode-button-foreground);}
      button:focus-visible {outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px;}
    </style></head><body>
    <h1>Kandidat #${detail.id}</h1>
    <p><strong>${escape(detail.verdict)}</strong> · ${escape(detail.evidence.begruendung)}</p>
    ${detail.evidence.fehlende_angabe ? `<p><strong>Offene Frage</strong> ${escape(detail.evidence.fehlende_angabe)}</p>` : ''}
    <div class="comparison">${offer(left, detail.evidence.beleg_links)}${offer(right, detail.evidence.beleg_rechts)}</div>
    <h2>Vorschau der Zusammenführung</h2>
    <ul>${detail.offers.map(item => `<li>${escape(item.quelle || item.url)} · ${escape(item.name)} ·
        ${item.preis == null ? 'Preis unbekannt' : escape(item.preis) + ' EUR'}
        <button data-source="${item.id}">Angebot öffnen</button></li>`).join('')}</ul>
    <p>Preisbereich ${ranges || 'Unbekannt'}</p>
    <button data-action="confirm">Zusammenführen</button>
    <button data-action="reject">Getrennt lassen</button>
    <button data-action="later">Später prüfen</button>
    <script nonce="${nonce}">
      const vscode = acquireVsCodeApi();
      document.addEventListener('click', event => {
        const button = event.target.closest('button');
        if (button) vscode.postMessage({ action: button.dataset.action, source: button.dataset.source });
      });
    </script></body></html>`;
}

async function review() {
    const folder = await workspace();
    if (!folder) return;
    const executable = await python(folder);
    const cli = (...args) => call(executable, folder.uri.fsPath, ...args);

    async function pick() {
        const candidates = await cli('list');
        if (!candidates.length) {
            vscode.window.showInformationMessage('Keine offenen Duplikatkandidaten.');
            return;
        }
        const item = await vscode.window.showQuickPick(candidates.map(candidate => ({
            label: `#${candidate.id} · ${candidate.offers.map(offer => offer.name || 'Ohne Namen').join(' / ')}`,
            description: candidate.verdict,
            detail: candidate.offers.map(offer => offer.quelle || offer.url).join(' · '),
            id: String(candidate.id)
        })), { matchOnDescription: true, matchOnDetail: true, placeHolder: 'Nach Name, Shop oder ID suchen' });
        if (!item) return;
        let detail = await cli('show', item.id);
        const panel = vscode.window.createWebviewPanel(
            'vwDuplicates.review', `Duplikat #${item.id}`, vscode.ViewColumn.One, { enableScripts: true }
        );
        panel.webview.html = content(detail);
        let busy = false;
        let disposed = false;
        panel.onDidDispose(() => { disposed = true; });
        const subscription = panel.webview.onDidReceiveMessage(async message => {
            if (busy) return;
            if (message.source) {
                const offer = detail.offers.find(item => String(item.id) === message.source);
                if (offer && /^https?:\/\//i.test(offer.url)) {
                    await vscode.env.openExternal(vscode.Uri.parse(offer.url));
                }
                return;
            }
            if (message.action === 'later') {
                panel.dispose();
                return;
            }
            if (!['confirm', 'reject'].includes(message.action)) return;
            busy = true;
            try {
                await cli(message.action, item.id, '--version', detail.version);
                if (!disposed) panel.dispose();
                vscode.window.showInformationMessage(message.action === 'confirm'
                    ? 'Angebote zusammengeführt.' : 'Angebote bleiben getrennt.');
                await pick();
            } catch (error) {
                vscode.window.showErrorMessage(error.message);
                if (!disposed) {
                    try {
                        detail = await cli('show', item.id);
                        panel.webview.html = content(detail);
                    } catch {
                        panel.dispose();
                    }
                }
            } finally {
                busy = false;
            }
        });
        panel.onDidDispose(() => subscription.dispose());
    }
    await pick();
}

function activate(context) {
    context.subscriptions.push(vscode.commands.registerCommand('vwDuplicates.review', async () => {
        try { await review(); }
        catch (error) { vscode.window.showErrorMessage(error.message); }
    }));
}

module.exports = { activate };
