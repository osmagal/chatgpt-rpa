# ChatGPT RPA — Extração de Dados de Boleto

RPA (Robotic Process Automation) que acessa o ChatGPT com uma sessão autenticada, envia um arquivo PDF de boleto bancário e retorna um JSON estruturado com todos os dados relevantes do documento.

---

## Como funciona

1. Restaura a sessão do usuário via cookies e localStorage salvos do navegador
2. Digita o prompt de extração no compositor do ChatGPT
3. Anexa o PDF pelo menu "Adicionar fotos e arquivos"
4. Aguarda a resposta completa do modelo
5. Extrai e salva o JSON retornado em `resultado.json`

---

## Pré-requisitos

- Cookie de sessão exportado para `cookies.json`
- Dados do LocalStorage exportados para `localStorage.txt`
- Arquivo PDF a ser analisado (`boleto_ficticio.pdf` por padrão)

> **Como exportar cookies e localStorage:** instale uma extensão de navegador como [Cookie-Editor](https://cookie-editor.com/) para exportar os cookies no formato JSON, e use o DevTools (F12 → Application → Local Storage) para copiar as chaves/valores para um arquivo `.txt` com o formato `chave\tvalor` (uma por linha).

---

## Estrutura do projeto

```
chatgpt-rpa/
├── NodeJS/
│   ├── rpa.js
│   ├── cookies.json
│   ├── localStorage.txt
│   ├── boleto_ficticio.pdf
│   └── resultado.json          # gerado após execução
├── Python/
│   ├── rpa.py
│   ├── cookies.json
│   ├── localStorage.txt
│   ├── boleto_ficticio.pdf
│   └── resultado.json          # gerado após execução
└── README.md
```

---

## Versão Node.js

### Requisitos

- Node.js 18+
- npm

### Instalação

```bash
cd NodeJS
npm install
npx playwright install chromium
```

### Configuração

Coloque na pasta `NodeJS/` os arquivos:

| Arquivo | Descrição |
|---|---|
| `cookies.json` | Cookies da sessão exportados do navegador |
| `localStorage.txt` | Dados do LocalStorage (formato `chave\tvalor`) |
| `boleto_ficticio.pdf` | PDF a ser analisado (substitua pelo seu arquivo) |

Para alterar o caminho do PDF ou o prompt, edite as constantes no topo de `rpa.js`:

```js
const PDF_PATH = path.join(__dirname, 'boleto_ficticio.pdf');
const PROMPT_TEXT = `...`;
```

### Execução

```bash
node rpa.js
```

### Saída esperada no terminal

```
Acessando chatgpt.com...
Aguardando área de composição...
Sessão autenticada com sucesso.
Digitando prompt...
Abrindo menu de anexo...
Enviando arquivo: /caminho/boleto_ficticio.pdf
Aguardando processamento do arquivo...
Enviando prompt...
Aguardando resposta do ChatGPT...
Geração iniciada, aguardando conclusão...
Resposta recebida. Extraindo conteúdo...
JSON extraído com sucesso.
Resultado salvo em: /caminho/resultado.json
```

---

## Versão Python

### Requisitos

- Python 3.10+
- pip

### Instalação

```bash
cd Python
pip install playwright
playwright install chromium
```

### Configuração

Coloque na pasta `Python/` os arquivos:

| Arquivo | Descrição |
|---|---|
| `cookies.json` | Cookies da sessão exportados do navegador |
| `localStorage.txt` | Dados do LocalStorage (formato `chave\tvalor`) |
| `boleto_ficticio.pdf` | PDF a ser analisado (substitua pelo seu arquivo) |

Para alterar o caminho do PDF ou o prompt, edite as constantes no topo de `rpa.py`:

```python
PDF_PATH = BASE_DIR / "boleto_ficticio.pdf"
PROMPT_TEXT = "..."
```

### Execução

```bash
python3 rpa.py
```

### Saída esperada no terminal

```
Acessando chatgpt.com...
Aguardando área de composição...
Sessão autenticada com sucesso.
Digitando prompt...
Abrindo menu de anexo...
Enviando arquivo: /caminho/boleto_ficticio.pdf
Aguardando processamento do arquivo...
Enviando prompt...
Aguardando resposta do ChatGPT...
Geração iniciada, aguardando conclusão...
Resposta recebida. Extraindo conteúdo...
JSON extraído com sucesso.
Resultado salvo em: /caminho/resultado.json
```

---

## Exemplo de saída (`resultado.json`)

```json
{
  "beneficiario": {
    "nome": "Binho Informática S/C Ltda",
    "cnpj_cpf": null,
    "agencia": "1234",
    "conta": "123456-0"
  },
  "pagador": {
    "nome": null,
    "cpf_cnpj": "803.986.914-52",
    "endereco": "São Paulo / SP"
  },
  "boleto": {
    "codigo_barras": "34192104190000026033419517515234567871283412345600",
    "linha_digitavel": "34195.17515 23456.787128 34123.456005 2 10419000002603",
    "valor": 260.35,
    "data_vencimento": "2026-04-17",
    "data_emissao": "2026-04-17",
    "nosso_numero": "175/12345678-7",
    "numero_documento": "0123"
  },
  "banco": {
    "nome": "Itaú",
    "codigo": "341"
  },
  "instrucoes": {
    "multa": "2% após o vencimento",
    "juros": null,
    "desconto": null,
    "mensagens": [
      "Receber até 10 dias após o vencimento",
      "Em caso de dúvidas entre em contato via ...",
      "Emitido via Devtools.com.br"
    ]
  }
}
```

---

## Observações

- O navegador abre em modo **visível** (`headless: false`) para que os mecanismos anti-bot do ChatGPT não bloqueiem a sessão. Para rodar em servidor sem display, utilize um display virtual como o `Xvfb`.
- Os cookies de sessão **expiram**. Se a autenticação falhar, exporte novamente os cookies e o localStorage do navegador.
- O script aguarda até **120 segundos** pela resposta do modelo. Documentos muito grandes podem exigir aumentar esse timeout.
