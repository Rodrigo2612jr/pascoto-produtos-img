#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Atualiza o feed do Instagram do tema.

Diferenca pro jeito antigo: as miniaturas sao BAIXADAS e servidas por este repo
(GitHub Pages). O CDN do Instagram assina as URLs e elas expiram em poucos dias,
entao guardar a URL crua no JSON fazia o feed do site "desconectar" toda vez que
o cron falhava. Com a imagem hospedada aqui, o feed continua de pe.

Uso:  python3 scripts/refresh_instagram.py
Token: env IG_TOKEN (Actions) ou ../Tema Tray/_ig_token.txt (local)
"""
import io, json, os, re, sys, urllib.request, urllib.error
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "ig"
BASE = "https://rodrigo2612jr.github.io/pascoto-produtos-img/ig"
UA = {"User-Agent": "Mozilla/5.0"}
# Post de promocao datada (% de desconto) vence e o feed da home nao sabe quando: fica fora.
PROMO = re.compile(r"semana do consumidor|\d+\s*%\s*(off|de desconto)", re.I)
# Marca e "loja" (decisao 15/10/2026): post que cita Mercadao/banca nao vai pro site (legenda vira aria-label).
FORA_DA_MARCA = re.compile(r"mercad[aã]o|mercado municipal|\bbancas?\b", re.I)

# Post de data que ja passou fica fora do feed do site (28/12/2026): (legenda, mes, ultimo dia) no ano do post.
DATADO = [(re.compile(r"\bnatal\b|natalin", re.I), 12, 25), (re.compile(r"black\s*friday|\bblack\b", re.I), 11, 30)]
# Legenda vira texto do site (aria-label e hover): alegacao que a Anvisa nao aceita em alimento nao entra.
# Posts que a legenda nao denuncia, mas a ARTE traz data vencida escrita (conferido a olho em 28/12/2026):
# "Checklist de Natal" (18/12), "Frutas secas que nao podem faltar no seu Natal" (09/12) e "Black 50% OFF" (23/11).
ESCONDER = {"18112243979328008", "17959602786293957", "18125082382943941"}
ALEGACAO = re.compile(r"\bsono\b|ins[oô]nia|ansiedade|colesterol|mem[oó]ria", re.I)

def data_passou(p, hoje=None):
    ano = (p.get("timestamp") or "")[:4]
    if not ano.isdigit(): return False
    return any(rx.search(p.get("caption") or "") and (hoje or date.today()) > date(int(ano), m, d) for rx, m, d in DATADO)

def leve(dados, lado=480):
    """Miniatura do feed: lado menor com 480 px, JPEG 78 (o card da home tem ate 200 px).
    Sem Pillow ou com imagem estranha devolve o original: o feed nunca quebra por isso."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(dados)).convert("RGB")
        k = lado / min(im.size)
        if k < 1: im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        b = io.BytesIO(); im.save(b, "JPEG", quality=78, optimize=True, progressive=True)
        return b.getvalue() if len(b.getvalue()) < len(dados) else dados
    except Exception as e:
        print(f"  aviso: miniatura nao reduzida ({e})"); return dados

def token():
    t = os.environ.get("IG_TOKEN")
    if t: return t.strip()
    f = ROOT.parent / "Tema Tray" / "_ig_token.txt"
    if f.exists(): return f.read_text().strip()
    sys.exit("IG_TOKEN nao encontrado")

def get(url, timeout=60):
    r = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read()

def main():
    campos = "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp"
    api = (f"https://graph.instagram.com/v21.0/me/media"
           f"?fields={campos}&limit=20&access_token={token()}")
    posts = json.loads(get(api).decode("utf-8")).get("data", [])
    print(f"{len(posts)} posts recebidos")
    DEST.mkdir(exist_ok=True)

    saida, mantidos = [], set()
    for p in posts:
        if len(saida) >= 8: break  # a home mostra 6, 8 de folga
        if PROMO.search(p.get("caption") or ""):
            print(f"  pulei {p.get('id')}: promocao datada na legenda"); continue
        if FORA_DA_MARCA.search(p.get("caption") or ""):
            print(f"  pulei {p.get('id')}: legenda cita Mercadao/banca"); continue
        if str(p.get("id")) in ESCONDER:
            print(f"  pulei {p.get('id')}: arte com data vencida (lista ESCONDER)"); continue
        if data_passou(p):
            print(f"  pulei {p.get('id')}: post de Natal ou Black Friday que ja passou"); continue
        if ALEGACAO.search(p.get("caption") or ""):
            print(f"  pulei {p.get('id')}: legenda com alegacao de saude"); continue
        mt = p.get("media_type", "IMAGE")
        origem = (p.get("thumbnail_url") if mt == "VIDEO" else p.get("media_url")) or p.get("media_url") or ""
        if not origem:
            print(f"  pulei {p.get('id')}: sem imagem"); continue
        nome = f"{p['id']}.jpg"
        try:
            dados = leve(get(origem))
        except Exception as e:
            print(f"  ERRO baixando {nome}: {e}"); continue
        (DEST / nome).write_bytes(dados)
        mantidos.add(nome)
        legenda = (p.get("caption") or "").strip()
        saida.append({
            "url": p.get("permalink", ""),
            "thumbnail": f"{BASE}/{nome}",
            "caption": legenda,
            "alt": legenda[:80] if legenda else "Post do Emporio Pascoto no Instagram",
            "media_type": mt,
            "timestamp": p.get("timestamp", ""),
        })
        print(f"  OK {nome} ({len(dados)//1024} KB) {legenda.splitlines()[0][:50] if legenda else ''}")

    if len(saida) < 4:
        sys.exit(f"ABORTADO: so {len(saida)} posts com imagem, nao vou publicar feed quebrado")

    (ROOT / "instagram-posts.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")

    for velho in DEST.glob("*.jpg"):           # limpa miniatura de post que saiu do feed
        if velho.name not in mantidos:
            velho.unlink(); print(f"  removido {velho.name} (fora do feed)")
    print(f"\nOK: {len(saida)} posts, imagens em ig/")

if __name__ == "__main__":
    if sys.argv[1:] == ["teste"]:
        from PIL import Image
        b = io.BytesIO(); Image.effect_noise((1080, 1920), 60).convert("RGB").save(b, "JPEG", quality=95)
        m = Image.open(io.BytesIO(leve(b.getvalue()))); assert m.size == (480, 853), m.size
        assert leve(b"nao e imagem") == b"nao e imagem"
        p = {"timestamp": "2026-12-21T16:42:50+0000", "caption": "classico natalino"}
        assert data_passou(p, date(2026, 12, 28)) and not data_passou(p, date(2026, 12, 24))
        assert not data_passou({"timestamp": "2026-12-23T00:00:00+0000", "caption": "sua ceia"}, date(2026, 12, 28))
        bf = {"timestamp": "2026-11-27T12:00:00+0000", "caption": "Hoje e o dia da Black Friday"}
        assert data_passou(bf, date(2026, 12, 28)) and not data_passou(bf, date(2026, 11, 27))
        assert ALEGACAO.search("regular o seu sono") and not ALEGACAO.search("sonho de valsa")
        print("ok teste"); sys.exit(0)
    main()
