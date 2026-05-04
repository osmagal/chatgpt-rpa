import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).parent
COOKIES_PATH = BASE_DIR / "cookies.json"
LOCAL_STORAGE_PATH = BASE_DIR / "localStorage.txt"
PDF_PATH = BASE_DIR / "boleto_ficticio.pdf"
OUTPUT_PATH = BASE_DIR / "resultado.json"

PROMPT_TEXT = (
    "Analise o documento PDF enviado (boleto bancário) e retorne um JSON estruturado "
    "com todos os dados relevantes encontrados. O JSON deve incluir, quando disponíveis:\n"
    "- beneficiario (nome, CNPJ/CPF, agência, conta)\n"
    "- pagador (nome, CPF/CNPJ, endereço)\n"
    "- boleto (código de barras, linha digitável, valor, data_vencimento, data_emissao, "
    "nosso_numero, numero_documento)\n"
    "- banco (nome, código)\n"
    "- instrucoes (multa, juros, desconto, mensagens)\n\n"
    "Retorne APENAS o JSON puro, sem texto adicional, sem markdown, sem explicações."
)


def parse_local_storage(file_path: Path) -> dict:
    result = {}
    for line in file_path.read_text(encoding="utf-8").splitlines():
        tab_idx = line.find("\t")
        if tab_idx == -1:
            continue
        key = line[:tab_idx].strip()
        value = line[tab_idx + 1:].strip()
        if key and value:
            result[key] = value
    return result


def normalize_same_site(value: str | None) -> str:
    if not value:
        return "Lax"
    v = value.lower()
    if v == "strict":
        return "Strict"
    if v in ("none", "no_restriction"):
        return "None"
    return "Lax"


def format_cookies(raw: list) -> list:
    formatted = []
    for c in raw:
        cookie = {
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c["path"],
            "secure": c.get("secure", False),
            "httpOnly": c.get("httpOnly", False),
            "sameSite": normalize_same_site(c.get("sameSite")),
        }
        if "expirationDate" in c:
            cookie["expires"] = int(c["expirationDate"])
        formatted.append(cookie)
    return formatted


def run():
    cookies = json.loads(COOKIES_PATH.read_text(encoding="utf-8"))
    local_storage_data = parse_local_storage(LOCAL_STORAGE_PATH)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )

        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
        )

        context.add_cookies(format_cookies(cookies))

        page = context.new_page()

        # Inject localStorage before navigation — bake the data into the script body
        ls_json = json.dumps(local_storage_data)
        page.add_init_script(
            f"""(() => {{
                const data = {ls_json};
                for (const [key, value] of Object.entries(data)) {{
                    try {{ localStorage.setItem(key, value); }} catch (_) {{}}
                }}
            }})();"""
        )

        print("Acessando chatgpt.com...")
        page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)

        print("Aguardando área de composição...")
        page.wait_for_selector("#composer-plus-btn", timeout=30000)
        print("Sessão autenticada com sucesso.")

        # Focus the composer area so the page registers user interaction
        textarea = page.locator("#prompt-textarea")
        textarea.click()
        page.wait_for_timeout(500)

        # Type the prompt first — split on \n and use Shift+Enter for line breaks
        # so the form is not accidentally submitted mid-typing
        print("Digitando prompt...")
        lines = PROMPT_TEXT.split("\n")
        for i, line in enumerate(lines):
            if line:
                textarea.press_sequentially(line, delay=10)
            if i < len(lines) - 1:
                textarea.press("Shift+Enter")

        # Attach the file after the prompt is fully typed
        print("Abrindo menu de anexo...")
        page.click("#composer-plus-btn")
        page.wait_for_selector('[role="menu"]', timeout=10000)

        menu_item = page.locator('[role="menuitem"]').filter(has_text="Adicionar fotos e arquivos").first
        menu_item.wait_for(state="visible", timeout=10000)

        print(f"Enviando arquivo: {PDF_PATH}")
        with page.expect_file_chooser(timeout=15000) as fc_info:
            menu_item.click()
        file_chooser = fc_info.value
        file_chooser.set_files(str(PDF_PATH))

        # Wait for the file to be processed before submitting
        print("Aguardando processamento do arquivo...")
        page.wait_for_timeout(3000)

        # Submit
        print("Enviando prompt...")
        textarea.press("Enter")

        # Wait for generation to start then finish
        print("Aguardando resposta do ChatGPT...")
        stop_selector = (
            '[data-testid="stop-button"], '
            'button[aria-label*="stop"], button[aria-label*="Stop"], '
            'button[aria-label*="parar"], button[aria-label*="Parar"]'
        )
        try:
            page.wait_for_selector(stop_selector, timeout=20000)
            print("Geração iniciada, aguardando conclusão...")
            page.wait_for_function(
                """() => {
                    const btns = document.querySelectorAll('button');
                    return !Array.from(btns).some(b =>
                        b.dataset.testid === 'stop-button' ||
                        (b.getAttribute('aria-label') || '').toLowerCase().includes('stop') ||
                        (b.getAttribute('aria-label') || '').toLowerCase().includes('parar')
                    );
                }""",
                timeout=120000,
            )
        except Exception:
            print("Aguardando tempo fixo para geração...")
            page.wait_for_timeout(45000)

        print("Resposta recebida. Extraindo conteúdo...")
        response_text = page.evaluate(
            """() => {
                const messages = document.querySelectorAll('[data-message-author-role="assistant"]');
                if (!messages.length) return null;
                const last = messages[messages.length - 1];
                return last.innerText || last.textContent;
            }"""
        )

        if not response_text:
            print("Não foi possível extrair a resposta.", file=sys.stderr)
            browser.close()
            return

        # Strip markdown code fences and parse JSON
        cleaned = re.sub(r"^```[a-z]*\n?", "", response_text, flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()

        try:
            parsed = json.loads(cleaned)
            print("JSON extraído com sucesso.")
        except json.JSONDecodeError:
            print("Resposta não é JSON puro. Salvando resposta bruta.")
            parsed = {"resposta_bruta": response_text}

        OUTPUT_PATH.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Resultado salvo em: {OUTPUT_PATH}")
        print(json.dumps(parsed, ensure_ascii=False, indent=2))

        browser.close()


if __name__ == "__main__":
    run()
