import os
import re
import time
import logging
import requests
from dataclasses import dataclass

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

from PIL import Image, ImageDraw, ImageSequence

# ========================= НАЛАШТУВАННЯ =========================

BASE_URL = "https://www.predsci.com/mhdweb/plot_2d.php"
BASE_DIR = r"C:\Users\HP\OneDrive\Desktop\Графік швидкості сонячного вітру"
TXT_FILE = os.path.join(BASE_DIR, "Список необхідних зображень.txt")
LOG_FILE = os.path.join(BASE_DIR, "mhdweb_download.log")

os.makedirs(BASE_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ]
)


# ========================= ДАНІ ЗАПИТУ =========================

@dataclass
class PlotRequest:
    year: int
    month: int
    day: int
    hour: int
    minute: int
    rotation: int
    longitude: float
    radius: float
    comet: str | None = None   # назва комети, якщо є


def sanitize_comet_name(name: str) -> str:
    s = name.strip()
    s = s.replace(" ", "_").replace("/", "_")
    s = re.sub(r"[^0-9A-Za-z_+-]", "", s)
    return s or "unknown"


# ========================= РОЗБІР TXT-ФАЙЛУ =========================
# Підтримуються два формати рядка:
# 1) Без назви комети:
#    MMDDYYYY HHMM CR LON R
# 2) З назвою комети:
#    COMET_NAME; MMDDYYYY HHMM CR LON R

def parse_requests_from_txt(path: str) -> list[PlotRequest]:
    reqs: list[PlotRequest] = []

    with open(path, encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            comet_name = None

            if ";" in line:
                name_part, rest = line.split(";", 1)
                comet_name = name_part.strip()
                rest = rest.strip()
                parts = rest.split()
            else:
                parts = line.split()

            if len(parts) != 5:
                logging.warning(
                    f"Рядок {line_num} - неправильна кількість колонок - пропущено"
                )
                continue

            date_str, time_str, rot_str, lon_str, rad_str = parts

            try:
                month = int(date_str[0:2])
                day = int(date_str[2:4])
                year = int(date_str[4:8])

                hour = int(time_str[0:2])
                minute = int(time_str[2:4])

                rotation = int(rot_str)
                longitude = float(lon_str.replace(",", "."))
                radius = float(rad_str.replace(",", "."))

                reqs.append(PlotRequest(
                    year=year, month=month, day=day,
                    hour=hour, minute=minute,
                    rotation=rotation,
                    longitude=longitude,
                    radius=radius,
                    comet=comet_name
                ))

                comet_info = f" comet='{comet_name}'" if comet_name else ""
                logging.info(
                    f"Рядок {line_num} - додано: "
                    f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d} "
                    f"CR{rotation} lon{longitude:.2f} r{radius:.2f}{comet_info}"
                )

            except Exception as e:
                logging.warning(
                    f"Рядок {line_num} - помилка парсингу - пропущено: {e}"
                )

    return reqs


# ========================= ІМ'Я ФАЙЛУ =========================

def build_filename(r: PlotRequest) -> str:
    comet_part = ""
    if r.comet:
        comet_part = "_" + sanitize_comet_name(r.comet)

    return os.path.join(
        BASE_DIR,
        f"{r.year:04d}{r.month:02d}{r.day:02d}_{r.hour:02d}{r.minute:02d}_"
        f"CR{r.rotation:04d}_lon{r.longitude:+07.2f}_r{r.radius:.2f}"
        f"{comet_part}.gif"
    )


# ========================= ДОПОМОЖНІ ФУНКЦІЇ SELENIUM =========================

def set_field(driver, field_id: str, value: str, js_call: str | None = None):
    wait = WebDriverWait(driver, 25)
    elem = wait.until(EC.element_to_be_clickable((By.ID, field_id)))
    driver.execute_script("arguments[0].value = '';", elem)
    elem.clear()
    elem.send_keys(value)
    if js_call:
        driver.execute_script(js_call)
    time.sleep(0.3)


def force_heliospheric_and_vr(driver):
    wait = WebDriverWait(driver, 25)

    try:
        helio_radio = wait.until(EC.element_to_be_clickable((By.ID, "helio")))
        if not helio_radio.is_selected():
            driver.execute_script("arguments[0].click();", helio_radio)
        driver.execute_script("setSolution();")
        logging.info("Solution = Heliospheric")
    except Exception as e:
        logging.warning(f"Не вдалося встановити Heliospheric: {e}")

    try:
        sel_el = wait.until(EC.presence_of_element_located((By.ID, "variable")))
        sel = Select(sel_el)
        sel.select_by_value("br")
        driver.execute_script("setVariable();")
        logging.info("Variable = Br")
    except Exception as e:
        logging.warning(f"Не вдалося встановити Br: {e}")


def configure_form(driver, r: PlotRequest):
    force_heliospheric_and_vr(driver)

    set_field(driver, "ps-year", str(r.year), "psSetDate('ps-year');")
    set_field(driver, "ps-cr-num", str(r.rotation), "psSetCrNum();")
    time.sleep(1.5)

    set_field(driver, "ps-cr-lon", f"{r.longitude:.2f}", "psSetCrLon();")
    set_field(driver, "scale", f"{r.radius:.2f}", "setScale();")

    set_field(driver, "ps-month", f"{r.month:02d}", "psSetDate('ps-month');")
    set_field(driver, "ps-day", f"{r.day:02d}", "psSetDate('ps-day');")
    set_field(driver, "ps-hour", f"{r.hour:02d}", "psSetDate('ps-hour');")
    set_field(driver, "ps-minute", f"{r.minute:02d}", "psSetDate('ps-minute');")

    submit = driver.find_element(By.CSS_SELECTOR, "input[type='submit']")
    driver.execute_script("arguments[0].click();", submit)
    logging.info("Submit натиснуто")


# ========================= ПІДПИС ЗОБРАЖЕННЯ =========================

def annotate_image(path: str, r: PlotRequest):
    try:
        with Image.open(path) as im:
            frames = []
            date_str = f"{r.day:02d}.{r.month:02d}.{r.year:04d}"
            if r.comet:
                text = f"{r.comet}  {date_str}"
            else:
                text = date_str

            for frame in ImageSequence.Iterator(im):
                frame = frame.convert("RGBA")
                draw = ImageDraw.Draw(frame)

                w = len(text) * 7 + 10
                h = 18

                draw.rectangle((5, 5, 5 + w, 5 + h), fill=(0, 0, 0, 160))
                draw.text((10, 8), text, fill=(255, 255, 255, 255))

                frames.append(frame)

            first = frames[0]
            extra = frames[1:]

            first.save(
                path,
                save_all=True,
                append_images=extra,
                loop=im.info.get("loop", 0),
                duration=im.info.get("duration", 100),
                disposal=im.info.get("disposal", 2)
            )

        logging.info(f"Підпис додано -> {os.path.basename(path)}")
    except Exception as e:
        logging.warning(f"Не вдалося додати підпис до {path}: {e}")


# ========================= ЗАВАНТАЖЕННЯ GIF =========================

def download_image(driver, out_path: str, r: PlotRequest):
    wait = WebDriverWait(driver, 120)
    img = wait.until(EC.presence_of_element_located((By.ID, "output-image")))

    def ready_src(_):
        src = img.get_attribute("src") or ""
        s = src.lower()
        if not src:
            return None
        if "loading" in s or "transparent" in s:
            return None
        if "plot_2d.gif" not in s:
            return None
        return src

    src = wait.until(ready_src)

    if src.startswith("//"):
        url = "https:" + src
    elif src.startswith("/"):
        url = "https://www.predsci.com" + src
    else:
        url = src

    logging.info(f"Завантаження зображення <- {url}")

    session = requests.Session()
    for cookie in driver.get_cookies():
        session.cookies.set(
            cookie["name"],
            cookie["value"],
            domain=cookie.get("domain", ".predsci.com")
        )

    headers = {"Referer": driver.current_url}
    resp = session.get(url, headers=headers, timeout=120)
    resp.raise_for_status()

    with open(out_path, "wb") as f:
        f.write(resp.content)

    logging.info(f"Збережено -> {os.path.basename(out_path)}")

    annotate_image(out_path, r)


# ========================= MAIN =========================

def main():
    reqs = parse_requests_from_txt(TXT_FILE)
    if not reqs:
        logging.error("Немає жодного коректного запиту")
        return

    options = webdriver.ChromeOptions()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])

    driver = webdriver.Chrome(options=options)

    try:
        for idx, r in enumerate(reqs, 1):
            out_path = build_filename(r)

            logging.info(
                f"[{idx}/{len(reqs)}] "
                f"{r.year}-{r.month:02d}-{r.day:02d} {r.hour:02d}:{r.minute:02d} "
                f"CR{r.rotation} lon{r.longitude:.2f} r{r.radius:.2f} "
                f"comet='{r.comet}'"
            )

            try:
                driver.get(BASE_URL)
                configure_form(driver, r)
                download_image(driver, out_path, r)
            except Exception as e:
                logging.error(f"[{idx}/{len(reqs)}] Помилка - пропущено рядок: {e}")
                try:
                    shot = os.path.join(BASE_DIR, f"ERROR_{idx:04d}.png")
                    driver.save_screenshot(shot)
                    logging.info(f"Скрін помилки -> {shot}")
                except Exception:
                    pass
                continue

            time.sleep(5)

    finally:
        driver.quit()
        logging.info("Робота завершена.")


if __name__ == "__main__":
    main()
