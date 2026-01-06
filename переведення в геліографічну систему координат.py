# -*- coding: utf-8 -*-
# Геоцентричні екваторіальні координати комети (RA, DEC) та геоцентрична відстань Δ з JPL Horizons.
# Вхід: TXT із рядками "<id>; YYYYMMDD HHMMSS" або "<id>; YYYYMMDD".
# Вивід: TSV і XLSX з колонками RA_deg, DEC_deg, Delta_AU.

import re
import math
from pathlib import Path
from collections import defaultdict
from typing import List, Optional, Tuple, Dict, Any
import sys

import pandas as pd
from astropy.time import Time
from astroquery.jplhorizons import Horizons

# — Шляхи —
PATH = Path(r"C:\Users\HP\OneDrive\Desktop\Події кометних хвостів\одноформатні-13год.txt")
OUT_TSV  = PATH.with_name("ra_dec_delta.txt")
OUT_XLSX = PATH.with_name("ra_dec_delta.xlsx")

# — Формат рядка —
FORMAT_RE = re.compile(
    r'^\s*(?P<id>[^;#]+?)\s*;\s*(?P<date>\d{8})(?:\s+(?P<time>\d{6}))?\s*$'
)

def to_iso(date_raw: str, time_raw: Optional[str] = None) -> str:
    if not re.fullmatch(r"\d{8}", date_raw):
        raise ValueError(f"Невірний формат дати: {date_raw}")
    time_raw = time_raw or "000000"
    if not re.fullmatch(r"\d{6}", time_raw):
        raise ValueError(f"Невірний формат часу: {time_raw}")
    y, m, d = date_raw[:4], date_raw[4:6], date_raw[6:8]
    hh, mm, ss = time_raw[:2], time_raw[2:4], time_raw[4:6]
    return f"{y}-{m}-{d} {hh}:{mm}:{ss}"

def parse_line(line: str) -> Optional[Tuple[str, str]]:
    s = line.strip()
    if not s or s.startswith("-") or s.startswith("#"):
        return None
    m = FORMAT_RE.match(s)
    if not m:
        return None
    comet_id = m.group("id").strip()
    date_raw = m.group("date")
    time_raw = m.group("time")
    return comet_id, to_iso(date_raw, time_raw)

def fetch_ephem_batch(comet_id: str, epochs_jd: List[float]):
    # Геоцентричні ефемериди: location="500"
    # DES=...;CAP знімає неоднозначність імен у Horizons
    cmd = f"DES={comet_id};CAP"
    obj = Horizons(id=cmd, location="500", epochs=epochs_jd, id_type="smallbody")
    return obj.ephemerides()

def extract_ephem(row: Any) -> Tuple[float, float, float]:
    ra = float(row["RA"])      # градуси
    dec = float(row["DEC"])    # градуси
    delta = float(row["delta"])# AU
    return ra, dec, delta

def read_lines_any_encoding(p: Path) -> List[str]:
    for enc in ("utf-8", "utf-8-sig", "cp1251", "latin-1"):
        try:
            return p.read_text(encoding=enc).splitlines()
        except Exception:
            continue
    raise RuntimeError("Не вдалося прочитати файл у типових кодуваннях")

def main() -> None:
    if not PATH.exists():
        print(f"Помилка: файл не існує → {PATH}", file=sys.stderr)
        return

    entries: List[Dict[str, Any]] = []
    groups: Dict[str, List[int]] = defaultdict(list)

    total = processed = skipped = 0
    results: List[Dict[str, Any]] = []

    # Парсинг
    for i, line in enumerate(read_lines_any_encoding(PATH), 1):
        total += 1
        parsed = parse_line(line)
        if not parsed:
            skipped += 1
            entries.append({"i": i, "ok": False, "line": line.rstrip()})
            continue
        comet_id, date_iso = parsed
        try:
            t = Time(date_iso, scale="utc")
        except ValueError:
            skipped += 1
            entries.append({"i": i, "ok": False, "line": line.rstrip()})
            continue
        ent = {"i": i, "ok": True, "comet_id": comet_id, "date_iso": date_iso, "t": t}
        entries.append(ent)
        groups[comet_id].append(len(entries) - 1)

    if not groups:
        print("Немає валідних записів.")
        return

    # Пакетні запити
    ephem_per_entry: Dict[int, Any] = {}
    for comet_id, idx_list in groups.items():
        epochs_jd = [entries[idx]["t"].jd for idx in idx_list]
        try:
            eph_tbl = fetch_ephem_batch(comet_id, epochs_jd)
            if len(eph_tbl) != len(idx_list):
                raise RuntimeError(f"Horizons повернув {len(eph_tbl)} рядків замість {len(idx_list)} епох")
            for idx, row in zip(idx_list, eph_tbl):
                ephem_per_entry[idx] = row
        except Exception as e:
            for idx in idx_list:
                try:
                    single_tbl = fetch_ephem_batch(comet_id, [entries[idx]["t"].jd])
                    ephem_per_entry[idx] = single_tbl[0]
                except Exception as e2:
                    ephem_per_entry[idx] = e2

    # Обробка
    for idx, ent in enumerate(entries):
        if not ent.get("ok", False):
            continue
        i = ent["i"]
        comet_id = ent["comet_id"]
        date_iso = ent["date_iso"]
        row_or_err = ephem_per_entry.get(idx)
        if row_or_err is None:
            skipped += 1
            continue
        if isinstance(row_or_err, Exception):
            skipped += 1
            continue

        try:
            ra, dec, delta = extract_ephem(row_or_err)
            results.append({
                "Номер рядка": i,
                "Комета": comet_id,
                "Дата/Час UTC": date_iso,
                "RA_deg": ra,
                "DEC_deg": dec,
                "Delta_AU": delta
            })
            processed += 1
        except Exception:
            skipped += 1

    if results:
        df = pd.DataFrame(results).sort_values(["Комета", "Дата/Час UTC", "Номер рядка"])
        df.to_csv(OUT_TSV, sep="\t", index=False, encoding="utf-8")
        try:
            df.to_excel(OUT_XLSX, index=False, engine="openpyxl")
        except Exception:
            pass

    print(f"Готово. Рядків: {total}; опрацьовано: {processed}; пропущено: {skipped}.")
    print(f"TSV: {OUT_TSV}")
    print(f"XLSX: {OUT_XLSX}")

if __name__ == "__main__":
    main()
