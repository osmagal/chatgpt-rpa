"""
Estende o expirationDate dos cookies que não são controlados servidor-lado
para um timestamp distante. Útil para evitar que o navegador/Playwright
descarte cookies antes da sessão real expirar.

NÃO altera (e não adianta alterar):
  - __Secure-next-auth.session-token  → JWE criptografado pela OpenAI
  - __cf_bm / __cflb / _cfuvid        → Cloudflare, regenerados a cada visita
  - Cookies sem expirationDate         → session cookies, sem efeito em arquivo
"""

import json
import datetime
from pathlib import Path

# Cookies cujo prazo é controlado pelo servidor — não há ganho em alterar
SERVER_CONTROLLED = {
    "__Secure-next-auth.session-token",
    "__Secure-next-auth.session-token.0",
    "__Secure-next-auth.session-token.1",
    "__cf_bm",
    "__cflb",
    "_cfuvid",
    "__Host-next-auth.csrf-token",
    "__Secure-next-auth.callback-url",
}

TARGET_YEAR = 2060
target_ts = datetime.datetime(TARGET_YEAR, 1, 1, tzinfo=datetime.timezone.utc).timestamp()

COOKIE_FILES = [
    Path(__file__).parent / "Python" / "cookies.json",
    Path(__file__).parent / "NodeJS" / "cookies.json",
]

for path in COOKIE_FILES:
    if not path.exists():
        print(f"[SKIP] {path} não encontrado")
        continue

    cookies = json.loads(path.read_text(encoding="utf-8"))
    changed = 0

    for cookie in cookies:
        if cookie["name"] in SERVER_CONTROLLED:
            continue
        if "expirationDate" not in cookie:
            continue
        old_ts = cookie["expirationDate"]
        old_date = datetime.datetime.fromtimestamp(old_ts, datetime.timezone.utc).strftime("%Y-%m-%d")
        cookie["expirationDate"] = target_ts
        print(f"  {cookie['name']:45s}  {old_date} → {TARGET_YEAR}")
        changed += 1

    path.write_text(json.dumps(cookies, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] {path}  ({changed} cookies atualizados)\n")

print("Pronto.")
print()
print("ATENÇÃO: o cookie __Secure-next-auth.session-token NÃO foi alterado.")
print("A sessão real expira quando o JWT interno expirar (veja a data original")
print("do arquivo). Quando isso acontecer, exporte os cookies novamente do")
print("navegador e substitua os arquivos cookies.json.")
