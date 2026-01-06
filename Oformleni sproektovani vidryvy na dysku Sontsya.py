# -*- coding: utf-8 -*-
# Проекція подій з k_format.txt на сонячний диск:
# - Для кожного рядка 'k ...' шукаємо всі плями 's ...' з того ж дня у файлі S_PATH
# - Рендеримо PNG-серію для L0 = 0..345 з кроком 15°
# Зображення без підписів сонячних плям.

import re
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# ---- Шляхи ----
K_PATH   = Path(r"C:\Users\HP\OneDrive\Desktop\Події кометних хвостів\k_format.txt")
S_PATH   = Path(r"C:\Users\HP\OneDrive\Desktop\Координати сонячних плям по рокам\з 1976-2018.txt")
BASE_OUT = Path(r"C:\Users\HP\OneDrive\Desktop\Оформлені спроектовані відриви на диску Сонця")
BASE_OUT.mkdir(parents=True, exist_ok=True)

# ---- Параметри ----
R = 1.0
FRAMES = 24
STEP_DEG = 15
B0_DEG = 0.0

# ---- Геометрія ----
def wrap180(x):
    y = ((x + 180.0) % 360.0) - 180.0
    return np.where(np.isclose(y, -180.0), 180.0, y)

def proj_xy(B_deg, CMD_deg, B0_deg=0.0):
    B = math.radians(B_deg)
    CMD = math.radians(CMD_deg)
    B0 = math.radians(B0_deg)
    x = R * math.cos(B) * math.sin(CMD)
    y = R * (math.sin(B)*math.cos(B0) - math.cos(B)*math.cos(CMD)*math.sin(B0))
    return x, y

def draw_graticule(ax, L0_deg, B0_deg=0.0, lat_step=15, cmd_step=15):
    lat_lines = list(range(-60, 61, lat_step))
    cmd_span = np.linspace(-90, 90, 361)
    for Bc in lat_lines:
        xs, ys = zip(*[proj_xy(Bc, cmd, B0_deg) for cmd in cmd_span])
        ax.plot(xs, ys, linewidth=0.4, linestyle=":", alpha=0.8)
    cmd_lines = list(range(-75, 76, cmd_step))
    lat_span = np.linspace(-90, 90, 361)
    for CMDc in cmd_lines:
        xs, ys = zip(*[proj_xy(lat, CMDc, B0_deg) for lat in lat_span])
        ax.plot(xs, ys, linewidth=0.4, linestyle=":", alpha=0.8)

deg_ticks = [-75, -60, -45, -30, -15, 0, 15, 30, 45, 60, 75]
xticks_pos = [R * math.sin(math.radians(t)) for t in deg_ticks]
yticks_pos = [R * math.sin(math.radians(t)) for t in deg_ticks]

# ---- Надійні парсери ----
_DIGITS = re.compile(r"\D+")

def _to_int(tok: str) -> int:
    s = _DIGITS.sub("", tok)
    return int(s) if s else 0

def _to_float(tok: str) -> float:
    tok = str(tok).strip().replace(",", ".")
    m = re.search(r"[+-]?\d+(?:\.\d+)?", tok)
    return float(m.group(0)) if m else 0.0

def read_k_events(path: Path) -> pd.DataFrame:
    # k YYYY MM DD HH mm SS 1 <Comet> 1 1 1 1 <B> <L> 1 1 1
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln or not ln.lower().startswith("k"):
                continue
            toks = ln.split()
            if len(toks) < 18:
                continue
            try:
                year   = _to_int(toks[1])
                month  = _to_int(toks[2])
                day    = _to_int(toks[3])
                hour   = _to_int(toks[4])
                minute = _to_int(toks[5])
                sec    = _to_int(toks[6])
                comet  = toks[8]
                B      = _to_float(toks[14])
                L      = _to_float(toks[15])
            except Exception:
                continue
            rows.append({
                "type": "k",
                "year": year, "month": month, "day": day,
                "hour": hour, "min": minute, "sec": sec,
                "comet": comet,
                "Heliographic_latitude": B,
                "Heliographic_longitude": L,
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date_key"] = df.apply(lambda r: f"{int(r.year):04d}{int(r.month):02d}{int(r.day):02d}", axis=1)
    return df

def read_spots_by_day(path: Path) -> pd.DataFrame:
    # s YYYY MM DD HH mm SS group spot ProjU ProjWS CorrU CorrWS B L LCM PosAngle r
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln or not ln.lower().startswith("s"):
                continue
            toks = ln.split()
            if len(toks) < 18:
                continue
            toks = toks[:18]
            try:
                year   = _to_int(toks[1])
                month  = _to_int(toks[2])
                day    = _to_int(toks[3])
                hour   = _to_int(toks[4])
                minute = _to_int(toks[5])
                sec    = _to_int(toks[6])
                group  = toks[7]
                spot   = toks[8]
                ProjU  = _to_float(toks[9])
                ProjWS = _to_float(toks[10])
                CorrU  = _to_float(toks[11])
                CorrWS = _to_float(toks[12])
                B      = _to_float(toks[13])
                L      = _to_float(toks[14])
            except Exception:
                continue
            rows.append({
                "type": "s",
                "year": year, "month": month, "day": day,
                "hour": hour, "min": minute, "sec": sec,
                "group": group, "spot": spot,
                "Projected_Umbra": ProjU,
                "Projected_Whole_Spot": ProjWS,
                "CorrU": CorrU, "CorrWS": CorrWS,
                "Heliographic_latitude": B,
                "Heliographic_longitude": L,
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date_key"] = df.apply(lambda r: f"{int(r.year):04d}{int(r.month):02d}{int(r.day):02d}", axis=1)
    return df

# ---- Рендер однієї події ----
def render_event(ev_row: pd.Series, spots_day_df: pd.DataFrame):
    def as_int(x):
        try:
            if pd.isna(x):
                return 0
        except Exception:
            pass
        try:
            return int(x)
        except Exception:
            try:
                return int(float(x))
            except Exception:
                return 0

    # Плями
    L_vals = spots_day_df["Heliographic_longitude"].to_numpy(float)
    B_vals = spots_day_df["Heliographic_latitude"].to_numpy(float)
    sizes = spots_day_df.get(
        "Projected_Umbra",
        pd.Series([0] * len(spots_day_df))
    ).fillna(0).clip(lower=0).to_numpy(float)

    if np.nanmax(sizes) == 0:
        sizes = np.full(len(spots_day_df), 30.0, dtype=float)
    else:
        smin, smax = 10.0, 200.0
        sminv, smaxv = np.nanmin(sizes), np.nanmax(sizes)
        sizes = smin + (sizes - sminv) / (smaxv - sminv + 1e-9) * (smax - smin)

    # Комета
    comet_L = float(ev_row["Heliographic_longitude"])
    comet_B = float(ev_row["Heliographic_latitude"])
    comet_label = str(ev_row["comet"])

    # Дата-час
    y   = as_int(ev_row["year"])
    m   = as_int(ev_row["month"])
    d   = as_int(ev_row["day"])
    hh  = as_int(ev_row["hour"])
    mm_ = as_int(ev_row["min"])
    ss  = as_int(ev_row["sec"])

    sub = f'proj_{comet_label.replace("/","_")}_{y:04d}{m:02d}{d:02d}_{hh:02d}{mm_:02d}{ss:02d}'
    out_dir = BASE_OUT / sub
    out_dir.mkdir(parents=True, exist_ok=True)

    # Кадри
    for n in range(FRAMES):
        L0 = n * STEP_DEG
        CMD = wrap180(L_vals - float(L0))
        vis = np.abs(CMD) <= 90.0

        xy = [proj_xy(float(b), float(cmd), B0_DEG)
              for b, cmd in zip(B_vals[vis], CMD[vis])]
        xr = [t[0] for t in xy]
        yr = [t[1] for t in xy]
        size_vis = sizes[vis]

        comet_CMD = wrap180(np.array([comet_L - L0]))[0]
        comet_in = abs(comet_CMD) <= 90.0
        cx, cy = proj_xy(comet_B, comet_CMD, B0_DEG)

        fig = plt.figure(figsize=(7, 7), dpi=150)
        ax = plt.gca()
        ax.set_aspect("equal", adjustable="box")
        ax.add_patch(plt.Circle((0, 0), R, fill=False, linewidth=1.2))
        draw_graticule(ax, L0, B0_DEG, lat_step=15, cmd_step=15)
        ax.plot([-R, R], [0, 0], linewidth=0.7, linestyle="--")
        ax.plot([0, 0], [-R, R], linewidth=0.7, linestyle="--")

        ax.scatter(xr, yr, s=size_vis, c="C0",
                   edgecolors="k", linewidths=0.5, alpha=0.9)

        if comet_in:
            ax.scatter([cx], [cy], s=180.0, c="red",
                       edgecolors="k", linewidths=0.8, zorder=5)
            ax.text(cx, cy, comet_label, fontsize=8,
                    color="red", ha="left", va="bottom")

        ax.set_xticks(xticks_pos, [str(int((L0 + t) % 360)) for t in deg_ticks])
        ax.set_yticks(yticks_pos, [str(t) for t in deg_ticks])
        ax.set_xlabel("L, °")
        ax.set_ylabel("B, °")

        pad = 0.08
        ax.set_xlim(-R - pad, R + pad)
        ax.set_ylim(-R - pad, R + pad)
        ax.set_title(f"{comet_label}  {y:04d}-{m:02d}-{d:02d} "
                     f"{hh:02d}:{mm_:02d}:{ss:02d}  L0={L0}°")

        fig.tight_layout()
        fig.savefig(out_dir / f"{sub}_L0_{L0:03d}.png")
        plt.close(fig)

# ---- Запуск ----
k_df = read_k_events(K_PATH)
s_df = read_spots_by_day(S_PATH)

for _, ev in k_df.iterrows():
    day_key = f"{int(ev.year):04d}{int(ev.month):02d}{int(ev.day):02d}"
    day_spots = s_df[s_df["date_key"] == day_key]
    if day_spots.empty:
        continue
    render_event(ev, day_spots)

print("OK")
