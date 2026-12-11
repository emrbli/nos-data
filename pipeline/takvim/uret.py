"""SINAV TAKVİMİ (bildirim kaynağı): nosakademi-web `lib/sinav-takvimi.ts`'ten `dist/takvim.json`.

Tek kaynak sitenin takvimidir (her olay ÖSYM belgesine bağlı `kaynak.url` taşır). Burada yalnız
uygulamanın sınavları (YKS ve KPSS ailesi) ve proje sahibinin seçtiği olay türleri süzülür:
sınav, başvuru başlangıcı/son günü, sonuç, tercih başlangıcı/son günü (2026-12-11). TAHMİNİ olay
alınmaz; kaynağı olmayan olay alınmaz. Geç başvuru günleri alınmaz (sahibin listesinde yok).

Tüketiciler: nos-ai (bildirim: açıklandı/değişti/yaklaşıyor ve takvim olayları), nos-academy
(sözleşme testi: takvim.ts ile karşılaştırma). Biçim:
  {"surum": 1, "uretim": ISO, "kaynak": "nosakademi-web lib/sinav-takvimi.ts@<commit>",
   "olaylar": [{kimlik, sinav: yks|kpss, hedefler: [...], tur, ad, tarih, saatli, durum, kaynakUrl}]}
`tarih`: İstanbul yerel saati, saatli ise "YYYY-MM-DDTHH:MM", değilse "YYYY-MM-DD".
`hedefler`: KPSS'de uygulamanın profil kodları (KPSS_LISANS, KPSS_ONLISANS, KPSS_ORTAOGRETIM,
KPSS_ALAN, DHBT, MEB_AGS, OABT); YKS'de boş.

  uv run python -m pipeline.takvim.uret [--site ../nosakademi-web]
"""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
DIST = KOK / "dist"
CIKTI = DIST / "takvim.json"
DISARI = Path(__file__).resolve().parent / "disari.ts"

KPSS_KODLARI = {"KPSS_LISANS", "KPSS_ONLISANS", "KPSS_ORTAOGRETIM", "KPSS_ALAN", "DHBT", "MEB_AGS"}


def site_olaylari(site: Path) -> tuple[list[dict], str]:
    ham = subprocess.run(
        ["npx", "tsx", "--tsconfig", "tsconfig.json", str(DISARI)], cwd=site, check=True, capture_output=True, text=True
    ).stdout
    # Takvim dosyalarına dokunan son commit (site HEAD'i değil): çıktı yalnız takvim değişince değişir, pin oynamaz.
    commit = subprocess.run(
        ["git", "log", "-1", "--format=%h %cI", "--", "lib/sinav-takvimi.ts", "content/kaynak.ts"], cwd=site, check=True, capture_output=True, text=True
    ).stdout.strip()
    kirli = subprocess.run(["git", "status", "--porcelain", "lib/sinav-takvimi.ts", "content/kaynak.ts"], cwd=site, capture_output=True, text=True).stdout.strip()
    return json.loads(ham), commit + ("+yerel-degisiklik" if kirli else "")


def hedefler(o: dict) -> list[str]:
    """Olayın KPSS hedefleri (uygulama profil kodları). Yalnız sitenin `sinav`ı ve kimliği kullanılır."""
    s = o["sinav"]
    if s == "MEB_AGS":
        # ÖABT oturumu ayrı hedef; başvuru ve sonuç AGS ile ÖABT'nin ortak olayıdır.
        if o["tur"] == "sinav":
            return ["OABT"] if "oabt" in o["id"] else ["MEB_AGS"]
        return ["MEB_AGS", "OABT"]
    if s == "KPSS_LISANS" and o["tur"] in ("basvuru", "sonuc"):
        # Lisans başvurusu ve sonucu Alan Bilgisi'ni kapsar (site adı: "KPSS Lisans ve Alan Bilgisi sonuçları").
        return ["KPSS_LISANS", "KPSS_ALAN"]
    return [s]


def yerel(iso: str, saatli: bool) -> str:
    """"2026-07-01T10:15:00+03:00" -> "2026-07-01T10:15" (saatli) ya da "2026-07-01"."""
    if not iso.endswith("+03:00"):
        raise SystemExit(f"beklenmeyen ofset: {iso}")
    return iso[:16] if saatli else iso[:10]


def donustur(olaylar: list[dict]) -> list[dict]:
    sonuc: list[dict] = []
    for o in olaylar:
        if o["sinav"] != "YKS" and o["sinav"] not in KPSS_KODLARI:
            continue
        if o["durum"] not in ("resmi", "gerceklesti"):
            continue  # tahmini olay bildirime girmez
        url = (o.get("kaynak") or {}).get("url")
        if not url:
            continue
        ortak = {
            "sinav": "yks" if o["sinav"] == "YKS" else "kpss",
            # `kapsar`: olayın kendi sınavı dışında ilgilendirdiği sınavlar (site, 2026-12-11; ör. KPSS-x/2 tercihi).
            "hedefler": [] if o["sinav"] == "YKS" else sorted(set(hedefler(o)) | {k for k in o.get("kapsar") or [] if k in KPSS_KODLARI}),
            "durum": o["durum"],
            "kaynakUrl": url,
        }
        saatli = not o.get("saatsiz") and o["baslangic"][11:16] != "00:00"
        if o["tur"] in ("sinav", "sonuc"):
            sonuc.append({"kimlik": o["id"], "tur": o["tur"], "ad": o["ad"], "tarih": yerel(o["baslangic"], saatli), "saatli": saatli, **ortak})
        elif o["tur"] in ("basvuru", "tercih"):
            on = "basvuru" if o["tur"] == "basvuru" else "tercih"
            sonuc.append({"kimlik": f"{o['id']}-bas", "tur": f"{on}_bas", "ad": o["ad"], "tarih": yerel(o["baslangic"], False), "saatli": False, **ortak})
            if o.get("bitis"):
                sonuc.append({"kimlik": f"{o['id']}-son", "tur": f"{on}_son", "ad": o["ad"], "tarih": yerel(o["bitis"], False), "saatli": False, **ortak})
        # gec-basvuru: alınmaz
    kimlikler = [x["kimlik"] for x in sonuc]
    if len(kimlikler) != len(set(kimlikler)):
        raise SystemExit("takvim: kimlik tekrarı")
    return sorted(sonuc, key=lambda x: (x["tarih"], x["kimlik"]))


def main() -> None:
    site = Path(sys.argv[sys.argv.index("--site") + 1]) if "--site" in sys.argv else KOK.parent / "nosakademi-web"
    olaylar, commit = site_olaylari(site)
    if "+yerel-degisiklik" in commit and "--kirli" not in sys.argv:
        raise SystemExit(f"nosakademi-web takviminde commit edilmemiş değişiklik var ({commit}); yayımlanmış kaynaktan üret ya da --kirli")
    veri = {
        "surum": 1,
        # Deterministik: üretim anı yerine kaynağın commit anı (aynı takvim aynı sha256).
        "uretim": commit.split(" ")[1].split("+")[0] if " " in commit else "",
        "kaynak": f"nosakademi-web lib/sinav-takvimi.ts@{commit.split(' ')[0]}{'+yerel-degisiklik' if commit.endswith('+yerel-degisiklik') else ''}",
        "olaylar": donustur(olaylar),
    }
    DIST.mkdir(exist_ok=True)
    CIKTI.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    import hashlib

    print(f"{CIKTI.relative_to(KOK)}: {len(veri['olaylar'])} olay ({veri['kaynak']})")
    print(f'pin: "sha256_takvim": "{hashlib.sha256(CIKTI.read_bytes()).hexdigest()}"')


if __name__ == "__main__":
    main()
