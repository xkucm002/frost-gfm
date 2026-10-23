#!/usr/bin/env python3
"""
Zrcadlí adresářový výpis webu (Apache/nginx autoindex, např. opendata.chmi.cz)
do lokální složky.

PRESET PRO PROJEKT FROST-GFM (spouštěj z ~/frost-gfm):
  # 0) nejdřív jen spočítat, co se stáhne (nic nestahuje)
  python stahni_chmi.py --preset frost --dry-run

  # 1) stáhnout: metadata + denní TMI, TMInoc, TPM, T  (~2,3 GB)
  python stahni_chmi.py --preset frost

  # volitelně navíc měsíční teplotu T a srážky SRA (charakteristika roku 2021, ~0,2 GB)
  python stahni_chmi.py --preset frost --with-monthly

  # volitelně 10min T, TMI, TPM pro vybrané měsíce (formát RRRR-MM, lze opakovat)
  # POZOR: formát data v názvu 10min souborů není ověřený -> vždy nejdřív --dry-run
  python stahni_chmi.py --preset frost --tenmin-month 2024-04 --dry-run

  Preset ukládá do data/raw/chmi/ se strukturou bez prefixu webu:
    data/raw/chmi/metadata/meta1.csv ...
    data/raw/chmi/data/daily/temperature/dly-<WSI>-TMI.csv ...

OBECNÉ POUŽITÍ (původní chování, cesty včetně celé struktury webu):
  python stahni_chmi.py https://opendata.chmi.cz/meteorology/climate/historical_csv/ --tree
  python stahni_chmi.py https://opendata.chmi.cz/meteorology/climate/historical_csv/data/daily/temperature/ --dry-run
  python stahni_chmi.py https://opendata.chmi.cz/meteorology/climate/historical_csv/data/daily/temperature/ --include='-T\\.csv$'

Opakované spuštění je bezpečné: hotové soubory (stejná velikost) se přeskočí,
přerušené stahování naváže tam, kde skončilo (na úrovni souborů).
"""
import argparse
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import RAW_DIR  # noqa: E402

BASE = "https://opendata.chmi.cz/meteorology/climate/historical_csv/"

# řádek výpisu: <a href="x">x</a>   04-Sep-2026 08:35   9114630
ROW = re.compile(
    r'<a href="(?P<href>[^"]+)">[^<]*</a>\s+\d{2}-\w{3}-\d{4} \d{2}:\d{2}\s+(?P<size>\S+)'
)
HREF = re.compile(r'<a href="(?P<href>[^"]+)"')

session = requests.Session()
session.headers["User-Agent"] = "stahni_chmi.py (osobni stahovani opendat)"


def get(url, retries=4, **kw):
    for pokus in range(retries):
        try:
            r = session.get(url, timeout=60, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if pokus == retries - 1:
                raise
            time.sleep(2 ** pokus)


def parse_listing(html):
    """Vrátí seznam (href, velikost|None)."""
    rows = [(m["href"], m["size"]) for m in ROW.finditer(html)]
    if not rows:  # jiný formát výpisu -> velikosti neznáme
        rows = [(m["href"], "-") for m in HREF.finditer(html)]
    out = []
    for href, size in rows:
        if href.startswith(("?", "/", "#")) or "://" in href or href.startswith(".."):
            continue  # odkazy na řazení, rodiče, cizí weby
        out.append((href, int(size) if size.isdigit() else None))
    return out


def crawl(start_url):
    """Projde adresáře do hloubky, vrací [(url, velikost)] všech souborů."""
    if not start_url.endswith("/"):
        start_url += "/"
    files, stack = [], [start_url]
    while stack:
        url = stack.pop()
        for href, size in parse_listing(get(url).text):
            full = urljoin(url, href)
            if not full.startswith(start_url):
                continue  # nikdy neopouštět zadaný podstrom
            if href.endswith("/"):
                stack.append(full)
            else:
                files.append((full, size))
        print(f"\rnalezeno souborů: {len(files)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    return files


def local_path(out_dir, url, root=None):
    """Cílová cesta. S root se z cesty odstraní prefix root (např. BASE)."""
    if root and url.startswith(root):
        rel = unquote(url[len(root):])
    else:
        rel = unquote(urlparse(url).path).lstrip("/")
    return Path(out_dir) / rel


def download(url, size, out_dir, root=None):
    dest = local_path(out_dir, url, root)
    if dest.exists() and (size is None or dest.stat().st_size == size):
        return "preskoceno", 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with get(url, stream=True) as r, open(part, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    if size is not None and part.stat().st_size != size:
        part.unlink(missing_ok=True)
        raise IOError(f"neuplna velikost: {url}")
    part.replace(dest)
    return "stazeno", dest.stat().st_size


def run_downloads(files, out_dir, workers, root=None):
    chyby = 0
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(download, u, s, out_dir, root): u for u, s in files}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                fut.result()
            except Exception as e:
                chyby += 1
                print(f"\nCHYBA {futs[fut]}: {e}", file=sys.stderr)
            print(f"\r{i}/{len(files)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    return chyby


def vypis_strom(start_url, files, depth):
    """Souhrn po složkách: počet souborů a velikost (včetně podsložek) + vzory názvů souborů."""
    if not start_url.endswith("/"):
        start_url += "/"
    agg = {}    # složka -> [počet souborů, bajty] včetně podsložek
    vzory = {}  # složka -> Counter vzorů názvů souborů ležících přímo v ní (čísla -> #)
    for url, size in files:
        casti = unquote(url[len(start_url):]).split("/")
        slozky, nazev = casti[:-1], casti[-1]
        for d in range(min(len(slozky), depth) + 1):
            k = "/".join(slozky[:d]) + "/" if d else "./"
            a = agg.setdefault(k, [0, 0])
            a[0] += 1
            a[1] += size or 0
        if len(slozky) <= depth:
            k = "/".join(slozky) + "/" if slozky else "./"
            vzory.setdefault(k, Counter())[re.sub(r"\d+", "#", nazev)] += 1
    for k in sorted(agg):
        n, b = agg[k]
        print(f"{b / 1e9:9.3f} GB {n:9d} souborů  {k}")
        for v, c in vzory.get(k, Counter()).most_common(8):
            print(f"{'':26}{c:9d}x  {v}")


# ---------------------------------------------------------------- preset frost
def frost_jobs(a):
    """(popis, url adresáře, regex na název souboru) pro projekt frost-gfm."""
    jobs = [
        ("metadata stanic", BASE + "metadata/",
         r"/meta\d+\.csv$"),
        ("denní teploty TMI, TMInoc, TPM, T", BASE + "data/daily/temperature/",
         r"/dly-[^/]*-(TMI|TMInoc|TPM|T)\.csv$"),
    ]
    if a.with_monthly:
        jobs += [
            ("měsíční teplota T", BASE + "data/monthly/temperature/",
             r"/mly-[^/]*-T\.csv$"),
            ("měsíční srážky SRA", BASE + "data/monthly/precipitation/",
             r"/mly-[^/]*-SRA\.csv$"),
        ]
    for ym in a.tenmin_month or []:
        m = re.fullmatch(r"(\d{4})-(\d{2})", ym)
        if not m:
            sys.exit(f"--tenmin-month musí být ve tvaru RRRR-MM, dostal jsem: {ym}")
        y, mm = m.groups()
        jobs.append((f"10min teploty T, TMI, TPM {ym}", BASE + f"data/10min/temperature/{y}/",
                     rf"/[^/]*-(T|TMI|TPM)-[^/]*{y}-?{mm}[^/]*\.csv$"))
    return jobs


def run_preset(a):
    out = Path(a.out or RAW_DIR / "chmi")
    print(f"cílová složka: {out.resolve()}")
    celkem_souboru, celkem_b, chyby = 0, 0, 0
    for popis, url, rx in frost_jobs(a):
        print(f"\n== {popis}\n   {url}")
        vse = crawl(url)
        vybrane = [f for f in vse if re.search(rx, f[0])]
        b = sum(s for _, s in vybrane if s is not None)
        print(f"   vybráno {len(vybrane)} z {len(vse)} souborů, {b / 1e9:.2f} GB")
        if not vybrane:
            print("   POZOR: nic nevyhovuje vzoru. Ukázka názvů v adresáři:")
            for u, _ in vse[:8]:
                print(f"     {u.rsplit('/', 1)[-1]}")
            continue
        per_el = Counter(re.search(rx, u).group(1) for u, _ in vybrane if re.search(rx, u).groups())
        if per_el:
            print("   podle prvku: " + ", ".join(f"{k} {v}" for k, v in sorted(per_el.items())))
        celkem_souboru += len(vybrane)
        celkem_b += b
        if not a.dry_run:
            chyby += run_downloads(vybrane, out, a.workers, root=BASE)
    print(f"\ncelkem {celkem_souboru} souborů, {celkem_b / 1e9:.2f} GB"
          + (" (dry-run, nic nestaženo)" if a.dry_run else f"; chyb: {chyby} (spusť znovu, doplní se jen chybějící)"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", nargs="?", help="URL adresáře (obecné použití; s --preset se nezadává)")
    ap.add_argument("--preset", choices=["frost"], help="předdefinovaná sada dat pro projekt")
    ap.add_argument("--with-monthly", action="store_true", help="preset frost: přidat měsíční T a SRA")
    ap.add_argument("--tenmin-month", action="append", metavar="RRRR-MM",
                    help="preset frost: přidat 10min T, TMI, TPM pro daný měsíc (lze opakovat)")
    ap.add_argument("--out", help="cílová složka (výchozí: data/raw/chmi s --preset, jinak stazeno)")
    ap.add_argument("--include", help="regex; stáhnout jen URL, které mu vyhovují")
    ap.add_argument("--exclude", help="regex; přeskočit URL, které mu vyhovují")
    ap.add_argument("--workers", type=int, default=4, help="paralelních stahování (výchozí 4, nepřeháněj to)")
    ap.add_argument("--dry-run", action="store_true", help="jen spočítat soubory a velikost")
    ap.add_argument("--tree", action="store_true", help="vypsat strukturu složek; nic nestahuje")
    ap.add_argument("--depth", type=int, default=99, help="hloubka výpisu u --tree")
    a = ap.parse_args()

    if a.preset:
        if a.url:
            ap.error("s --preset nezadávej URL")
        return run_preset(a)
    if not a.url:
        ap.error("zadej URL, nebo použij --preset frost")

    files = crawl(a.url)
    if a.include:
        files = [f for f in files if re.search(a.include, f[0])]
    if a.exclude:
        files = [f for f in files if not re.search(a.exclude, f[0])]

    znama = sum(s for _, s in files if s is not None)
    nezn = sum(1 for _, s in files if s is None)
    print(f"souborů: {len(files)}, celkem {znama / 1e9:.2f} GB" + (f" (+{nezn} s neznámou velikostí)" if nezn else ""))
    if a.tree:
        print()
        vypis_strom(a.url, files, a.depth)
    if a.dry_run or a.tree or not files:
        return
    chyby = run_downloads(files, a.out or "stazeno", a.workers)
    print(f"hotovo, chyb: {chyby} (spusť znovu, doplní se jen chybějící)")


if __name__ == "__main__":
    main()