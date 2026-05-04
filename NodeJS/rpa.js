const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const COOKIES_PATH = path.join(__dirname, 'cookies.json');
const LOCAL_STORAGE_PATH = path.join(__dirname, 'localStorage.txt');
const PDF_PATH = path.join(__dirname, 'boleto_ficticio.pdf');
const OUTPUT_PATH = path.join(__dirname, 'resultado.json');

const PROMPT_TEXT = `Analise o documento PDF enviado (boleto bancário) e retorne um JSON estruturado com todos os dados relevantes encontrados. O JSON deve incluir, quando disponíveis:
- beneficiario (nome, CNPJ/CPF, agência, conta)
- pagador (nome, CPF/CNPJ, endereço)
- boleto (código de barras, linha digitável, valor, data_vencimento, data_emissao, nosso_numero, numero_documento)
- banco (nome, código)
- instrucoes (multa, juros, desconto, mensagens)

Retorne APENAS o JSON puro, sem texto adicional, sem markdown, sem explicações.`;

function parseLocalStorage(filePath) {
  const content = fs.readFileSync(filePath, 'utf8');
  const lines = content.split('\n').filter(l => l.trim());
  const result = {};

  for (const line of lines) {
    const tabIdx = line.indexOf('\t');
    if (tabIdx === -1) continue;
    const key = line.substring(0, tabIdx).trim();
    const value = line.substring(tabIdx + 1).trim();
    if (key && value) {
      result[key] = value;
    }
  }
  return result;
}

async function run() {
  const cookies = JSON.parse(fs.readFileSync(COOKIES_PATH, 'utf8'));
  const localStorageData = parseLocalStorage(LOCAL_STORAGE_PATH);

  const browser = await chromium.launch({
    headless: false,
    args: ['--no-sandbox', '--disable-blink-features=AutomationControlled'],
  });

  const context = await browser.newContext({
    userAgent:
      'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    viewport: { width: 1280, height: 900 },
  });

  // Inject cookies
  const formattedCookies = cookies.map((c) => {
    const cookie = {
      name: c.name,
      value: c.value,
      domain: c.domain,
      path: c.path,
      secure: c.secure ?? false,
      httpOnly: c.httpOnly ?? false,
      sameSite: normalizeSameSite(c.sameSite),
    };
    if (c.expirationDate) {
      cookie.expires = Math.floor(c.expirationDate);
    }
    return cookie;
  });

  await context.addCookies(formattedCookies);

  const page = await context.newPage();

  // Inject localStorage before navigation
  await page.addInitScript((data) => {
    for (const [key, value] of Object.entries(data)) {
      try {
        localStorage.setItem(key, value);
      } catch (_) {}
    }
  }, localStorageData);

  console.log('Acessando chatgpt.com...');
  await page.goto('https://chatgpt.com/', { waitUntil: 'domcontentloaded', timeout: 60000 });

  // Wait for the composer to be ready (sign of a logged-in session)
  console.log('Aguardando área de composição...');
  await page.waitForSelector('#composer-plus-btn', { timeout: 30000 });
  console.log('Sessão autenticada com sucesso.');

  // Focus the composer area first so the page recognises user interaction
  await page.click('#prompt-textarea');
  await page.waitForTimeout(500);

  // Open the attachment menu
  console.log('Abrindo menu de anexo...');
  await page.click('#composer-plus-btn');

  // Wait for the menu to render
  await page.waitForSelector('[role="menu"]', { timeout: 10000 });

  // Click "Adicionar fotos e arquivos" — intercept the file chooser dialog
  const menuItem = page.locator('[role="menuitem"]').filter({ hasText: 'Adicionar fotos e arquivos' }).first();
  await menuItem.waitFor({ state: 'visible', timeout: 10000 });

  console.log(`Enviando arquivo: ${PDF_PATH}`);
  const [fileChooser] = await Promise.all([
    page.waitForEvent('filechooser', { timeout: 15000 }),
    menuItem.click(),
  ]);
  await fileChooser.setFiles(PDF_PATH);

  // Wait for attachment thumbnail/indicator in the composer
  console.log('Aguardando processamento do arquivo...');
  await page.waitForTimeout(3000);

  // Wait for the upload indicator to disappear (thumbnail or filename appears)
  console.log('Aguardando upload do arquivo...');
  await page.waitForTimeout(3000);

  // Type the prompt in the textarea
  console.log('Digitando prompt...');
  const textarea = page.locator('#prompt-textarea');
  await textarea.click();
  await textarea.pressSequentially(PROMPT_TEXT, { delay: 10 });

  // Submit with Enter
  console.log('Enviando prompt...');
  await textarea.press('Enter');

  // Wait for ChatGPT to start generating
  console.log('Aguardando resposta do ChatGPT...');
  try {
    // Wait for the stop/cancel button to appear (streaming started)
    await page.waitForSelector('[data-testid="stop-button"], button[aria-label*="stop"], button[aria-label*="Stop"], button[aria-label*="parar"], button[aria-label*="Parar"]', { timeout: 20000 });
    console.log('Geração iniciada, aguardando conclusão...');
    // Wait for it to disappear (streaming done)
    await page.waitForFunction(() => {
      const btns = document.querySelectorAll('button');
      return !Array.from(btns).some(b =>
        b.dataset.testid === 'stop-button' ||
        (b.getAttribute('aria-label') || '').toLowerCase().includes('stop') ||
        (b.getAttribute('aria-label') || '').toLowerCase().includes('parar')
      );
    }, { timeout: 120000 });
  } catch {
    console.log('Aguardando tempo fixo para geração...');
    await page.waitForTimeout(45000);
  }

  console.log('Resposta recebida. Extraindo conteúdo...');

  // Extract the last assistant message
  const responseText = await page.evaluate(() => {
    const messages = document.querySelectorAll('[data-message-author-role="assistant"]');
    if (!messages.length) return null;
    const last = messages[messages.length - 1];
    return last.innerText || last.textContent;
  });

  if (!responseText) {
    console.error('Não foi possível extrair a resposta.');
    await browser.close();
    return;
  }

  // Try to parse the JSON from the response
  let parsed;
  try {
    // Strip possible markdown code fences
    const cleaned = responseText.replace(/^```[a-z]*\n?/i, '').replace(/\n?```$/i, '').trim();
    parsed = JSON.parse(cleaned);
    console.log('JSON extraído com sucesso.');
  } catch {
    console.warn('Resposta não é JSON puro. Salvando resposta bruta.');
    parsed = { resposta_bruta: responseText };
  }

  fs.writeFileSync(OUTPUT_PATH, JSON.stringify(parsed, null, 2), 'utf8');
  console.log(`Resultado salvo em: ${OUTPUT_PATH}`);
  console.log(JSON.stringify(parsed, null, 2));

  await browser.close();
}

function normalizeSameSite(value) {
  if (!value) return 'Lax';
  const v = value.toLowerCase();
  if (v === 'strict') return 'Strict';
  if (v === 'none' || v === 'no_restriction') return 'None';
  return 'Lax';
}

run().catch((err) => {
  console.error('Erro fatal:', err);
  process.exit(1);
});
