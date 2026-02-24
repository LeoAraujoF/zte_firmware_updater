import logging
import platform
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

import config

Locator = Tuple[str, str]
ProgressCallback = Callable[[Dict[str, Any]], None]

LOCATOR_MAP = {
    "id": By.ID,
    "name": By.NAME,
    "css": By.CSS_SELECTOR,
    "xpath": By.XPATH,
    "class": By.CLASS_NAME,
    "tag": By.TAG_NAME,
}


class UpdaterError(Exception):
    """Erro funcional da automacao."""


def setup_logger() -> logging.Logger:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = config.LOG_DIR / f"updater_{datetime.now().strftime('%Y%m%d')}.txt"

    logger = logging.getLogger("zte_updater")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def emit_progress(
    progress_callback: Optional[ProgressCallback],
    step: str,
    state: str,
    message: str,
    **extra: Any,
) -> None:
    if not progress_callback:
        return

    payload: Dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "step": step,
        "state": state,
        "message": message,
    }
    payload.update(extra)

    try:
        progress_callback(payload)
    except Exception:
        # Callback nunca deve interromper o fluxo de upgrade.
        pass


def status(message: str, logger: logging.Logger) -> None:
    print(message)
    logger.info(message)


def write_result_line(model: str, firmware_file: str, result: str, details: str) -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    result_file = config.LOG_DIR / f"resultados_{datetime.now().strftime('%Y%m%d')}.txt"
    line = (
        f"{datetime.now().isoformat(timespec='seconds')} | "
        f"modelo={model or 'NAO_DETECTADO'} | "
        f"firmware={firmware_file or 'NAO_SELECIONADO'} | "
        f"resultado={result} | {details}\n"
    )
    with result_file.open("a", encoding="utf-8") as f:
        f.write(line)


def ping_once(host: str, timeout_ms: int = 1000) -> bool:
    if platform.system().lower().startswith("win"):
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), host]
    else:
        timeout_s = max(1, int(timeout_ms / 1000))
        cmd = ["ping", "-c", "1", "-W", str(timeout_s), host]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return result.returncode == 0
    except OSError:
        return False


def wait_initial_connectivity(host: str, timeout_s: int, logger: logging.Logger) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if ping_once(host):
            return True
        time.sleep(1)
    return False


def wait_for_reboot(host: str, max_wait_s: int, stable_pings_required: int, logger: logging.Logger) -> bool:
    deadline = time.monotonic() + max_wait_s
    down_seen = False
    stable_hits = 0

    while time.monotonic() < deadline:
        reachable = ping_once(host)

        if not down_seen:
            if not reachable:
                down_seen = True
                status("[STATUS] Equipamento entrou em reboot (ping caiu).", logger)
        else:
            if reachable:
                stable_hits += 1
                status(
                    f"[STATUS] Retorno do equipamento detectado ({stable_hits}/{stable_pings_required}).",
                    logger,
                )
                if stable_hits >= stable_pings_required:
                    return True
            else:
                stable_hits = 0

        time.sleep(3)

    # Em alguns ambientes o ping pode nao cair mesmo durante o reboot.
    if not down_seen and ping_once(host):
        status("[STATUS] Ping nao caiu; equipamento ainda esta acessivel.", logger)
        return True

    return False


def build_driver() -> webdriver.Chrome:
    options = Options()
    if config.BROWSER_HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--ignore-certificate-errors")
    options.add_argument("--disable-dev-shm-usage")

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
    except Exception:
        # Fallback offline: usa ChromeDriver já instalado no PATH do sistema.
        driver = webdriver.Chrome(options=options)

    driver.set_page_load_timeout(config.PAGE_LOAD_TIMEOUT_SECONDS)
    return driver


def normalize_locator(locator: Locator) -> Tuple[str, str]:
    strategy, value = locator
    by = LOCATOR_MAP.get(strategy.lower())
    if not by:
        raise ValueError(f"Estrategia de locator invalida: {strategy}")
    return by, value


def get_locators(key: str, model: Optional[str] = None) -> List[Locator]:
    locators: List[Locator] = list(config.GLOBAL_LOCATORS.get(key, []))
    if model and model in config.MODEL_PROFILES:
        locators = list(config.MODEL_PROFILES[model].get(key, [])) + locators

    seen = set()
    unique: List[Locator] = []
    for item in locators:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _find_in_current_context(driver: webdriver.Chrome, locators: Sequence[Locator], visible: bool, clickable: bool):
    for locator in locators:
        by, value = normalize_locator(locator)
        elements = driver.find_elements(by, value)
        for element in elements:
            if visible and not element.is_displayed():
                continue
            if clickable and not (element.is_displayed() and element.is_enabled()):
                continue
            return element
    return None


def _find_in_any_context(
    driver: webdriver.Chrome,
    locators: Sequence[Locator],
    visible: bool = False,
    clickable: bool = False,
):
    driver.switch_to.default_content()
    found = _find_in_current_context(driver, locators, visible=visible, clickable=clickable)
    if found:
        return found

    frames = driver.find_elements(By.CSS_SELECTOR, "iframe,frame")
    for frame in frames:
        found_in_frame = None
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(frame)
            found_in_frame = _find_in_current_context(driver, locators, visible=visible, clickable=clickable)
            if found_in_frame:
                return found_in_frame
        except WebDriverException:
            continue
        finally:
            if not found_in_frame:
                driver.switch_to.default_content()

    return None


def _get_all_page_sources(driver: webdriver.Chrome) -> str:
    sources: List[str] = []

    driver.switch_to.default_content()
    try:
        sources.append(driver.page_source)
    except WebDriverException:
        pass

    frames = driver.find_elements(By.CSS_SELECTOR, "iframe,frame")
    for frame in frames:
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(frame)
            sources.append(driver.page_source)
        except WebDriverException:
            continue
        finally:
            driver.switch_to.default_content()

    return "\n".join(sources)


def _contains_known_model(page_source_text: str) -> bool:
    page_upper = page_source_text.upper()
    for keywords in config.MODEL_KEYWORDS.values():
        if any(k.upper() in page_upper for k in keywords):
            return True
    return False


def _save_login_debug(driver: webdriver.Chrome, logger: logging.Logger) -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_file = config.LOG_DIR / f"login_debug_{stamp}.html"
    png_file = config.LOG_DIR / f"login_debug_{stamp}.png"

    try:
        html_file.write_text(_get_all_page_sources(driver), encoding="utf-8")
    except Exception as exc:
        logger.warning("Falha ao salvar HTML de debug do login: %s", exc)

    try:
        driver.switch_to.default_content()
        driver.save_screenshot(str(png_file))
    except Exception as exc:
        logger.warning("Falha ao salvar screenshot de debug do login: %s", exc)

    logger.info("Debug de login salvo em: %s e %s", html_file, png_file)


def wait_for_any_element(
    driver: webdriver.Chrome,
    locators: Sequence[Locator],
    timeout: int,
    visible: bool = False,
    clickable: bool = False,
):
    def _predicate(drv):
        drv.switch_to.default_content()
        found = _find_in_current_context(drv, locators, visible, clickable)
        if found:
            return found

        frames = drv.find_elements(By.CSS_SELECTOR, "iframe,frame")
        for frame in frames:
            found_in_frame = None
            try:
                drv.switch_to.default_content()
                drv.switch_to.frame(frame)
                found_in_frame = _find_in_current_context(drv, locators, visible, clickable)
                if found_in_frame:
                    return found_in_frame
            except WebDriverException:
                continue
            finally:
                if not found_in_frame:
                    drv.switch_to.default_content()

        return False

    return WebDriverWait(driver, timeout).until(_predicate)


def click_first_available(driver: webdriver.Chrome, locators: Sequence[Locator], timeout: int) -> None:
    element = wait_for_any_element(driver, locators, timeout=timeout, visible=True, clickable=True)
    try:
        element.click()
    except WebDriverException:
        driver.execute_script("arguments[0].click();", element)


def login(
    driver: webdriver.Chrome,
    logger: logging.Logger,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> None:
    username = username if username is not None else config.USERNAME
    password = password if password is not None else config.PASSWORD

    status("[STATUS] Abrindo interface web do equipamento...", logger)
    driver.get(config.BASE_URL)

    username_el = wait_for_any_element(
        driver,
        get_locators("username"),
        timeout=config.DEFAULT_WAIT_SECONDS,
        visible=True,
    )
    password_el = wait_for_any_element(
        driver,
        get_locators("password"),
        timeout=config.DEFAULT_WAIT_SECONDS,
        visible=True,
    )

    username_el.clear()
    username_el.send_keys(username)
    password_el.clear()
    password_el.send_keys(password)

    status("[STATUS] Realizando login...", logger)
    click_first_available(driver, get_locators("login_button"), timeout=10)

    def login_done_or_error(drv):
        drv.switch_to.default_content()

        all_sources = _get_all_page_sources(drv)
        user_still_present = _find_in_any_context(drv, get_locators("username"), visible=False, clickable=False)
        pass_still_present = _find_in_any_context(drv, get_locators("password"), visible=False, clickable=False)
        login_form_visible = bool(user_still_present and pass_still_present)

        # Prioriza sinais de sucesso para reduzir falso positivo de "login invalido".
        if drv.current_url.rstrip("/") != config.BASE_URL.rstrip("/"):
            return "ok"
        if _contains_known_model(all_sources):
            return "ok"
        if not login_form_visible:
            return "ok"

        login_error = _find_in_any_context(drv, get_locators("login_error"), visible=True, clickable=False)
        if login_error and login_error.text.strip():
            return "error"

        return False

    try:
        result = WebDriverWait(driver, config.DEFAULT_WAIT_SECONDS).until(login_done_or_error)
    except TimeoutException as exc:
        _save_login_debug(driver, logger)
        raise UpdaterError("Timeout apos tentativa de login. Ajuste os locators de login em config.py.") from exc

    if result == "error":
        _save_login_debug(driver, logger)
        raise UpdaterError("Login invalido ou rejeitado pelo equipamento.")

    driver.switch_to.default_content()
    status("[STATUS] Login concluido.", logger)


def detect_model(driver: webdriver.Chrome) -> str:
    # 1. Tenta ler o modelo diretamente dos elementos HTML conhecidos.
    #    Prioriza elementos com IDs especificos (pdtVer, DeviceName, etc.).
    direct_locators = [
        (By.ID, "pdtVer"),
        (By.ID, "DeviceName"),
        (By.ID, "modelName"),
        (By.ID, "ProductName"),
    ]
    for by, value in direct_locators:
        for element in driver.find_elements(by, value):
            txt = element.text.strip()
            if txt and len(txt) < 40:
                return txt

    # 2. Tenta via locators configurados em config.
    for locator in get_locators("model_text"):
        by, value = normalize_locator(locator)
        for element in driver.find_elements(by, value):
            txt = element.text.strip()
            if txt and len(txt) < 40:
                return txt

    # 3. Fallback: busca por keywords conhecidas no HTML.
    page_source = driver.page_source
    page_upper = page_source.upper()
    for model, keywords in config.MODEL_KEYWORDS.items():
        if any(keyword.upper() in page_upper for keyword in keywords):
            return model

    raise UpdaterError(
        "Nao foi possivel detectar o modelo automaticamente. "
        "Verifique se o equipamento esta acessivel e com a interface carregada."
    )


def get_absolute_urls(url_key: str, model: str) -> List[str]:
    urls: List[str] = []

    for u in config.MODEL_PROFILES.get(model, {}).get(url_key, []):
        urls.append(u)
    for u in config.GLOBAL_LOCATORS.get(url_key, []):
        urls.append(u)

    resolved: List[str] = []
    seen = set()
    base_ts = int(time.time() * 1000)
    for i, u in enumerate(urls):
        ts = str(base_ts + i)
        dynamic_url = u.replace("{ts}", ts)
        if "_type=menuView" in dynamic_url and "_=" not in dynamic_url:
            join_char = "&" if "?" in dynamic_url else "?"
            dynamic_url = f"{dynamic_url}{join_char}_={ts}"

        full = (
            dynamic_url
            if dynamic_url.startswith("http://") or dynamic_url.startswith("https://")
            else f"{config.BASE_URL}{dynamic_url}"
        )
        if full not in seen:
            seen.add(full)
            resolved.append(full)

    return resolved


def run_warmup_urls(driver: webdriver.Chrome, model: str, url_key: str, logger: logging.Logger) -> None:
    warmup_urls = get_absolute_urls(url_key, model)
    if not warmup_urls:
        return

    status(f"[STATUS] Executando warmup de navegacao: {url_key} ({len(warmup_urls)} URLs)", logger)
    for url in warmup_urls:
        try:
            driver.get(url)
        except WebDriverException:
            continue
        time.sleep(0.5)
    time.sleep(1)


def _fetch_post_urls(driver: webdriver.Chrome, model: str, url_key: str, logger: logging.Logger) -> None:
    """Executa requisicoes pos-navegacao via fetch JS, sem sair da pagina atual."""
    post_urls = get_absolute_urls(url_key, model)
    for url in post_urls:
        try:
            driver.execute_script("fetch(arguments[0]);", url)
            time.sleep(0.3)
        except WebDriverException:
            continue


def is_not_found_page(driver: webdriver.Chrome) -> bool:
    try:
        source = driver.page_source.upper()
    except WebDriverException:
        return False

    markers = [
        "404",
        "NOT FOUND",
        "PAGE NOT FOUND",
        "PAGINA NAO ENCONTRADA",
    ]
    return any(marker in source for marker in markers)


def has_upgrade_context(driver: webdriver.Chrome) -> bool:
    try:
        current_url = driver.current_url or ""
    except WebDriverException:
        current_url = ""

    if "_tag=firmwareUpgr" in current_url:
        return True

    try:
        source = _get_all_page_sources(driver).upper()
    except WebDriverException:
        return False

    markers = [
        "FIRMWAREUPGR",
        "FIRMWARE UPGR",
        "FIRMWARE UPGRADE",
    ]
    return any(marker in source for marker in markers)


def go_to_upgrade_page(driver: webdriver.Chrome, model: str, logger: logging.Logger) -> None:
    status("[STATUS] Buscando pagina de upgrade...", logger)
    firmware_input_locators = get_locators("firmware_input", model=model)
    run_warmup_urls(driver, model, "upgrade_warmup_urls", logger)

    for url in get_absolute_urls("upgrade_urls", model):
        try:
            driver.get(url)
        except WebDriverException:
            continue

        if is_not_found_page(driver):
            status(f"[STATUS] URL de upgrade retornou 404, pulando: {url}", logger)
            continue

        try:
            wait_for_any_element(driver, firmware_input_locators, timeout=15)
            _fetch_post_urls(driver, model, "upgrade_post_urls", logger)
            status(f"[STATUS] Pagina de upgrade localizada por URL: {url}", logger)
            return
        except TimeoutException:
            if has_upgrade_context(driver):
                _fetch_post_urls(driver, model, "upgrade_post_urls", logger)
                status(
                    f"[STATUS] Contexto de upgrade detectado (sem input imediato), seguindo: {url}",
                    logger,
                )
                return
            continue

    try:
        driver.get(config.BASE_URL)
    except WebDriverException:
        pass

    try:
        click_first_available(driver, get_locators("upgrade_menu", model=model), timeout=10)
        try:
            wait_for_any_element(driver, firmware_input_locators, timeout=10)
        except TimeoutException:
            if not has_upgrade_context(driver):
                raise
        status("[STATUS] Pagina de upgrade localizada por menu.", logger)
        return
    except TimeoutException as exc:
        raise UpdaterError(
            "Nao foi possivel abrir a pagina de upgrade. "
            "Ajuste upgrade_urls e upgrade_menu em config.py."
        ) from exc


def _get_firmware_dir(model: str) -> Path:
    """Retorna a pasta de firmware para o modelo, com fallback automatico."""
    folder = config.FIRMWARE_DIRECTORY_BY_MODEL.get(model)
    if folder:
        return folder
    # Fallback: tenta localizar pasta com o nome exato do modelo.
    auto_folder = config.BASE_DIR / "firmwares" / model
    if auto_folder.exists():
        return auto_folder
    # Tenta match parcial (ex: modelo "F6600" pode usar pasta "F6600P").
    firmwares_root = config.BASE_DIR / "firmwares"
    if firmwares_root.exists():
        for subdir in sorted(firmwares_root.iterdir(), reverse=True):
            if subdir.is_dir() and (model.upper() in subdir.name.upper() or subdir.name.upper() in model.upper()):
                return subdir
    return auto_folder  # Retorna o path esperado mesmo que nao exista (erro sera dado depois).


def _get_reset_dir(model: str) -> Path:
    """Retorna a pasta de reset para o modelo, com fallback automatico."""
    folder = config.RESET_FILE_DIRECTORY_BY_MODEL.get(model)
    if folder:
        return folder
    auto_folder = config.BASE_DIR / "reset_files" / model
    if auto_folder.exists():
        return auto_folder
    reset_root = config.BASE_DIR / "reset_files"
    if reset_root.exists():
        for subdir in sorted(reset_root.iterdir(), reverse=True):
            if subdir.is_dir() and (model.upper() in subdir.name.upper() or subdir.name.upper() in model.upper()):
                return subdir
    return auto_folder


def list_firmware_files(model: str) -> List[Path]:
    folder = _get_firmware_dir(model)

    if not folder.exists():
        raise UpdaterError(
            f"Pasta de firmware inexistente para {model}: {folder}\n"
            f"Crie a pasta e coloque os arquivos .bin/.img dentro."
        )

    candidates = [
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in config.FIRMWARE_EXTENSIONS
    ]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates


def choose_firmware_file(model: str, logger: logging.Logger) -> Path:
    preferred = config.PREFERRED_FIRMWARE_FILE_BY_MODEL.get(model)
    folder = _get_firmware_dir(model)

    if preferred:
        selected = folder / preferred
        if not selected.exists():
            status(f"[STATUS] Firmware preferencial '{preferred}' nao encontrado, buscando alternativas...", logger)
        else:
            status(f"[STATUS] Firmware preferencial selecionado: {selected.name}", logger)
            return selected

    candidates = list_firmware_files(model)
    if not candidates:
        raise UpdaterError(f"Nenhum arquivo .bin/.img encontrado em {folder}")

    selected = candidates[0]
    status(f"[STATUS] Firmware selecionado automaticamente: {selected.name}", logger)
    return selected


def list_reset_files(model: str) -> List[Path]:
    folder = _get_reset_dir(model)

    if not folder.exists():
        raise UpdaterError(
            f"Pasta de arquivo de reset inexistente para {model}: {folder}\n"
            f"Crie a pasta e coloque os arquivos de reset dentro."
        )

    candidates = [
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in config.RESET_FILE_EXTENSIONS
    ]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates


def choose_reset_file(model: str, logger: logging.Logger) -> Path:
    preferred = config.PREFERRED_RESET_FILE_BY_MODEL.get(model)
    folder = _get_reset_dir(model)

    if preferred:
        selected = folder / preferred
        if not selected.exists():
            status(f"[STATUS] Arquivo de reset preferencial '{preferred}' nao encontrado, buscando alternativas...", logger)
        else:
            status(f"[STATUS] Arquivo de reset preferencial selecionado: {selected.name}", logger)
            return selected

    candidates = list_reset_files(model)
    if not candidates:
        raise UpdaterError(f"Nenhum arquivo de reset valido encontrado em {folder}")

    selected = candidates[0]
    status(f"[STATUS] Arquivo de reset selecionado automaticamente: {selected.name}", logger)
    return selected


def extract_version_token(text: str) -> Optional[str]:
    match = re.search(r"([Vv]?\d+(?:[._-]\d+)+)", text)
    return match.group(1) if match else None


def to_version_tuple(version_text: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version_text))


def compare_versions(a: Tuple[int, ...], b: Tuple[int, ...]) -> int:
    max_len = max(len(a), len(b))
    aa = a + (0,) * (max_len - len(a))
    bb = b + (0,) * (max_len - len(b))
    if aa < bb:
        return -1
    if aa > bb:
        return 1
    return 0


def get_current_firmware_version(driver: webdriver.Chrome, model: str) -> Optional[str]:
    texts: List[str] = []
    for locator in get_locators("current_firmware_text", model=model):
        by, value = normalize_locator(locator)
        for element in driver.find_elements(by, value):
            txt = element.text.strip()
            if txt:
                texts.append(txt)

    if not texts:
        source = driver.page_source
        match = re.search(
            r"(?:firmware|software|version|versao)[^\n\r<:]*[:\s]+([Vv]?\d+(?:[._-]\d+)+)",
            source,
            flags=re.IGNORECASE,
        )
        if match:
            return match.group(1)
        return None

    joined = " | ".join(texts)
    return extract_version_token(joined)


def validate_not_downgrade(
    driver: webdriver.Chrome,
    model: str,
    selected_firmware: Path,
    logger: logging.Logger,
) -> None:
    if not config.BLOCK_POSSIBLE_DOWNGRADE:
        return

    current_version = get_current_firmware_version(driver, model)
    target_version = extract_version_token(selected_firmware.name)

    if not current_version or not target_version:
        status("[STATUS] Nao foi possivel inferir versoes para verificar downgrade. Seguindo com atualizacao.", logger)
        return

    current_tuple = to_version_tuple(current_version)
    target_tuple = to_version_tuple(target_version)

    if compare_versions(target_tuple, current_tuple) < 0:
        raise UpdaterError(
            f"Downgrade bloqueado: firmware alvo ({target_version}) menor que atual ({current_version})."
        )


def upload_and_start_upgrade(
    driver: webdriver.Chrome,
    model: str,
    firmware_file: Path,
    logger: logging.Logger,
) -> None:
    firmware_input_locators = get_locators("firmware_input", model=model)
    try:
        firmware_input = wait_for_any_element(
            driver,
            firmware_input_locators,
            timeout=config.DEFAULT_WAIT_SECONDS,
            visible=False,
        )
    except TimeoutException:
        # Segunda tentativa: reabre explicitamente o contexto de firmwareUpgr.
        for url in get_absolute_urls("upgrade_urls", model):
            if "_tag=firmwareUpgr" not in url:
                continue
            try:
                driver.get(url)
            except WebDriverException:
                continue
            try:
                firmware_input = wait_for_any_element(
                    driver,
                    firmware_input_locators,
                    timeout=max(12, int(config.DEFAULT_WAIT_SECONDS / 2)),
                    visible=False,
                )
                break
            except TimeoutException:
                continue
        else:
            raise UpdaterError(
                "Campo de upload de firmware nao encontrado. "
                "Ajuste locators de firmware_input em config.py."
            )

    driver.execute_script(
        "arguments[0].style.display='block'; arguments[0].style.visibility='visible';",
        firmware_input,
    )

    status("[STATUS] Enviando arquivo de firmware...", logger)
    firmware_input.send_keys(str(firmware_file.resolve()))

    WebDriverWait(driver, 10).until(lambda d: firmware_input.get_attribute("value"))
    status("[STATUS] Upload concluido. Iniciando atualizacao...", logger)

    click_first_available(driver, get_locators("upgrade_button", model=model), timeout=10)

    try:
        alert = WebDriverWait(driver, 5).until(EC.alert_is_present())
        alert.accept()
        status("[STATUS] Confirmacao do popup aceita.", logger)
    except TimeoutException:
        pass

    try:
        click_first_available(driver, get_locators("confirm_button", model=model), timeout=5)
        status("[STATUS] Confirmacao adicional acionada.", logger)
    except TimeoutException:
        pass


def go_to_factory_reset_page(driver: webdriver.Chrome, model: str, logger: logging.Logger) -> None:
    status("[STATUS] Buscando pagina de reset de fabrica...", logger)
    reset_probe_locators = (
        get_locators("reset_file_input", model=model) + get_locators("reset_upload_button", model=model)
        if config.RESET_USES_FILE
        else get_locators("reset_button", model=model)
    )
    run_warmup_urls(driver, model, "reset_warmup_urls", logger)

    for url in get_absolute_urls("reset_urls", model):
        try:
            driver.get(url)
        except WebDriverException:
            continue

        if is_not_found_page(driver):
            status(f"[STATUS] URL de reset retornou 404, pulando: {url}", logger)
            continue

        try:
            wait_for_any_element(driver, reset_probe_locators, timeout=15)
            _fetch_post_urls(driver, model, "reset_post_urls", logger)
            status(f"[STATUS] Pagina de reset localizada por URL: {url}", logger)
            return
        except TimeoutException:
            continue

    try:
        driver.get(config.BASE_URL)
    except WebDriverException:
        pass

    try:
        click_first_available(driver, get_locators("reset_menu", model=model), timeout=10)
        wait_for_any_element(driver, reset_probe_locators, timeout=10)
        status("[STATUS] Pagina de reset localizada por menu.", logger)
        return
    except TimeoutException as exc:
        raise UpdaterError(
            "Nao foi possivel abrir a pagina de reset de fabrica. "
            "Ajuste reset_urls/reset_menu/reset_button/reset_file_input em config.py."
        ) from exc


def execute_factory_reset(driver: webdriver.Chrome, model: str, logger: logging.Logger) -> None:
    status("[STATUS] Iniciando restauracao para padrao de fabrica...", logger)
    if config.RESET_USES_FILE:
        reset_file = choose_reset_file(model, logger)
        reset_input = wait_for_any_element(
            driver,
            get_locators("reset_file_input", model=model),
            timeout=config.DEFAULT_WAIT_SECONDS,
            visible=False,
        )
        driver.execute_script(
            "arguments[0].style.display='block'; arguments[0].style.visibility='visible';",
            reset_input,
        )
        status("[STATUS] Enviando arquivo de reset...", logger)
        reset_input.send_keys(str(reset_file.resolve()))
        WebDriverWait(driver, 10).until(lambda d: reset_input.get_attribute("value"))

        try:
            click_first_available(driver, get_locators("reset_upload_button", model=model), timeout=10)
        except TimeoutException:
            click_first_available(driver, get_locators("reset_button", model=model), timeout=10)
    else:
        click_first_available(driver, get_locators("reset_button", model=model), timeout=10)

    try:
        alert = WebDriverWait(driver, 5).until(EC.alert_is_present())
        alert.accept()
        status("[STATUS] Confirmacao de reset via popup aceita.", logger)
    except TimeoutException:
        pass

    try:
        click_first_available(driver, get_locators("reset_confirm_button", model=model), timeout=5)
        status("[STATUS] Confirmacao adicional de reset acionada.", logger)
    except TimeoutException:
        # Algumas interfaces usam o mesmo locator de confirmacao geral.
        try:
            click_first_available(driver, get_locators("confirm_button", model=model), timeout=3)
            status("[STATUS] Confirmacao adicional de reset (fallback) acionada.", logger)
        except TimeoutException:
            pass


def go_to_wifi_page(driver: webdriver.Chrome, model: str, logger: logging.Logger) -> None:
    status("[STATUS] Buscando pagina de configuracao Wi-Fi...", logger)
    wifi_probe_locators = (
        get_locators("wifi_apply_button", model=model)
        + get_locators("wifi_ssid_24", model=model)
        + get_locators("wifi_password_24", model=model)
    )
    run_warmup_urls(driver, model, "wifi_warmup_urls", logger)

    for url in get_absolute_urls("wifi_urls", model):
        try:
            driver.get(url)
        except WebDriverException:
            continue

        if is_not_found_page(driver):
            status(f"[STATUS] URL de Wi-Fi retornou 404, pulando: {url}", logger)
            continue

        try:
            wait_for_any_element(driver, wifi_probe_locators, timeout=15)
            _fetch_post_urls(driver, model, "wifi_post_urls", logger)
            status(f"[STATUS] Pagina Wi-Fi localizada por URL: {url}", logger)
            return
        except TimeoutException:
            continue

    try:
        driver.get(config.BASE_URL)
    except WebDriverException:
        pass

    try:
        click_first_available(driver, get_locators("wifi_menu", model=model), timeout=10)
        wait_for_any_element(driver, wifi_probe_locators, timeout=10)
        status("[STATUS] Pagina Wi-Fi localizada por menu.", logger)
        return
    except TimeoutException as exc:
        raise UpdaterError(
            "Nao foi possivel abrir a pagina de Wi-Fi. "
            "Ajuste wifi_urls/wifi_menu em config.py."
        ) from exc


def _set_input_value(driver: webdriver.Chrome, element, value: str) -> None:
    try:
        element.clear()
        element.send_keys(value)
    except WebDriverException:
        driver.execute_script("arguments[0].value = arguments[1];", element, value)

    # Forca disparo de eventos para UIs reativas.
    driver.execute_script(
        "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
        "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));",
        element,
    )


def _fill_required_field(
    driver: webdriver.Chrome,
    locators: Sequence[Locator],
    value: str,
    timeout: int,
    field_name: str,
) -> None:
    if not value:
        raise UpdaterError(f"Valor vazio para campo obrigatorio: {field_name}.")

    try:
        element = wait_for_any_element(driver, locators, timeout=timeout)
    except TimeoutException as exc:
        raise UpdaterError(
            f"Campo obrigatorio nao encontrado: {field_name}. "
            f"Ajuste os locators de {field_name} em config.py."
        ) from exc

    _set_input_value(driver, element, value)


def _fill_optional_field(
    driver: webdriver.Chrome,
    locators: Sequence[Locator],
    value: str,
    timeout: int,
) -> bool:
    if not value:
        return False

    try:
        element = wait_for_any_element(driver, locators, timeout=timeout)
    except TimeoutException:
        return False

    _set_input_value(driver, element, value)
    return True


def configure_wifi(driver: webdriver.Chrome, model: str, logger: logging.Logger) -> None:
    status("[STATUS] Aplicando configuracoes de SSID e senha Wi-Fi...", logger)

    _fill_required_field(
        driver,
        get_locators("wifi_ssid_24", model=model),
        config.WIFI_SSID_24G,
        timeout=10,
        field_name="wifi_ssid_24",
    )
    _fill_required_field(
        driver,
        get_locators("wifi_password_24", model=model),
        config.WIFI_PASSWORD_24G,
        timeout=10,
        field_name="wifi_password_24",
    )

    if config.WIFI_CONFIGURE_5G:
        ssid_5g_ok = _fill_optional_field(
            driver,
            get_locators("wifi_ssid_5", model=model),
            config.WIFI_SSID_5G,
            timeout=6,
        )
        pass_5g_ok = _fill_optional_field(
            driver,
            get_locators("wifi_password_5", model=model),
            config.WIFI_PASSWORD_5G,
            timeout=6,
        )
        if not ssid_5g_ok and not pass_5g_ok:
            status("[STATUS] Campos 5G nao localizados; seguindo com configuracao 2.4G.", logger)

    click_first_available(driver, get_locators("wifi_apply_button", model=model), timeout=10)
    status("[STATUS] Botao de aplicar/salvar Wi-Fi acionado.", logger)

    try:
        alert = WebDriverWait(driver, 5).until(EC.alert_is_present())
        alert.accept()
        status("[STATUS] Confirmacao de Wi-Fi via popup aceita.", logger)
    except TimeoutException:
        pass

    try:
        click_first_available(driver, get_locators("confirm_button", model=model), timeout=4)
        status("[STATUS] Confirmacao adicional de Wi-Fi acionada.", logger)
    except TimeoutException:
        pass


def get_post_reset_credentials(model: str) -> Tuple[str, str]:
    username = config.POST_RESET_USERNAME_BY_MODEL.get(model, config.POST_RESET_USERNAME)
    password = config.POST_RESET_PASSWORD_BY_MODEL.get(model, config.POST_RESET_PASSWORD)
    return username, password


def run(progress_callback: Optional[ProgressCallback] = None) -> int:
    logger = setup_logger()
    model_detected = ""
    firmware_name = ""
    driver = None

    status("[STATUS] Inicio da automacao de upgrade de firmware ZTE.", logger)
    emit_progress(progress_callback, "startup", "running", "Automacao iniciada")

    try:
        if config.PING_BEFORE_START:
            status("[STATUS] Testando conectividade inicial (ping)...", logger)
            emit_progress(progress_callback, "ping", "running", "Testando conectividade com o equipamento")
            if not wait_initial_connectivity(config.DEVICE_IP, config.PING_TIMEOUT_SECONDS, logger):
                raise UpdaterError(
                    f"Sem resposta de ping para {config.DEVICE_IP}. Verifique cabo RJ45 e IP fixo do notebook."
                )
            status("[STATUS] Conectividade OK.", logger)
            emit_progress(progress_callback, "ping", "done", "Conectividade validada")

        # Fase 1: Upgrade de firmware.
        emit_progress(progress_callback, "login", "running", "Acessando pagina e realizando login")
        driver = build_driver()
        login(driver, logger, username=config.USERNAME, password=config.PASSWORD)
        emit_progress(progress_callback, "login", "done", "Login concluido")

        model_detected = detect_model(driver)
        status(f"[STATUS] Modelo detectado: {model_detected}", logger)
        emit_progress(
            progress_callback,
            "model",
            "done",
            f"Modelo detectado: {model_detected}",
            model=model_detected,
        )

        firmware_file = choose_firmware_file(model_detected, logger)
        firmware_name = firmware_file.name
        emit_progress(
            progress_callback,
            "firmware",
            "done",
            f"Firmware selecionado: {firmware_name}",
            model=model_detected,
            firmware=firmware_name,
        )

        emit_progress(progress_callback, "upgrade_page", "running", "Navegando para pagina de upgrade")
        go_to_upgrade_page(driver, model_detected, logger)
        emit_progress(progress_callback, "upgrade_page", "done", "Pagina de upgrade encontrada")

        validate_not_downgrade(driver, model_detected, firmware_file, logger)

        emit_progress(progress_callback, "upload", "running", "Realizando upload do firmware")
        upload_and_start_upgrade(driver, model_detected, firmware_file, logger)
        emit_progress(progress_callback, "upload", "done", "Upload concluido")
        emit_progress(progress_callback, "upgrade_start", "done", "Processo de atualizacao iniciado")

        status("[STATUS] Atualizacao iniciada. Aguardando reboot do equipamento...", logger)
        emit_progress(progress_callback, "reboot", "running", "Aguardando reboot e retorno do ping")

        reboot_ok = wait_for_reboot(
            config.DEVICE_IP,
            max_wait_s=config.POST_UPGRADE_MAX_WAIT_SECONDS,
            stable_pings_required=config.REBOOT_STABLE_PINGS_REQUIRED,
            logger=logger,
        )

        if not reboot_ok:
            raise UpdaterError("Tempo de reboot excedido ou equipamento nao voltou a responder no ping.")

        emit_progress(
            progress_callback,
            "reboot",
            "done",
            "Reboot finalizado e ping restaurado",
            model=model_detected,
            firmware=firmware_name,
        )

        if driver:
            driver.quit()
            driver = None

        # Fase 2: Reset de fabrica.
        if config.RUN_FACTORY_RESET_AFTER_UPGRADE:
            emit_progress(progress_callback, "reset_login", "running", "Realizando login para reset de fabrica")
            driver = build_driver()
            post_reset_username, post_reset_password = get_post_reset_credentials(model_detected)
            login(
                driver,
                logger,
                username=post_reset_username,
                password=post_reset_password,
            )
            emit_progress(progress_callback, "reset_login", "done", "Login para reset concluido")

            emit_progress(progress_callback, "reset_page", "running", "Navegando para pagina de reset")
            go_to_factory_reset_page(driver, model_detected, logger)
            emit_progress(progress_callback, "reset_page", "done", "Pagina de reset localizada")

            emit_progress(progress_callback, "reset_apply", "running", "Aplicando restauracao padrao de fabrica")
            execute_factory_reset(driver, model_detected, logger)
            emit_progress(progress_callback, "reset_apply", "done", "Reset de fabrica iniciado")

            status("[STATUS] Aguardando reboot apos reset de fabrica...", logger)
            emit_progress(progress_callback, "reset_reboot", "running", "Aguardando reboot apos reset")
            reset_reboot_ok = wait_for_reboot(
                config.DEVICE_IP,
                max_wait_s=config.POST_RESET_MAX_WAIT_SECONDS,
                stable_pings_required=config.REBOOT_STABLE_PINGS_REQUIRED,
                logger=logger,
            )
            if not reset_reboot_ok:
                raise UpdaterError("Tempo excedido aguardando reboot apos reset de fabrica.")

            emit_progress(progress_callback, "reset_reboot", "done", "Reboot apos reset concluido")

            if driver:
                driver.quit()
                driver = None

        # Fase 3: Configuracao de SSID e senha Wi-Fi.
        if config.CONFIGURE_WIFI_AFTER_RESET:
            emit_progress(progress_callback, "wifi_login", "running", "Realizando login para configurar Wi-Fi")
            driver = build_driver()
            post_reset_username, post_reset_password = get_post_reset_credentials(model_detected)
            login(
                driver,
                logger,
                username=post_reset_username,
                password=post_reset_password,
            )
            emit_progress(progress_callback, "wifi_login", "done", "Login para Wi-Fi concluido")

            emit_progress(progress_callback, "wifi_page", "running", "Navegando para pagina de Wi-Fi")
            go_to_wifi_page(driver, model_detected, logger)
            emit_progress(progress_callback, "wifi_page", "done", "Pagina de Wi-Fi localizada")

            emit_progress(progress_callback, "wifi_apply", "running", "Aplicando SSID e senha Wi-Fi")
            configure_wifi(driver, model_detected, logger)
            emit_progress(progress_callback, "wifi_apply", "done", "Configuracao Wi-Fi aplicada")

        completed_actions = ["firmware atualizado"]
        if config.RUN_FACTORY_RESET_AFTER_UPGRADE:
            completed_actions.append("padrao de fabrica restaurado")
        if config.CONFIGURE_WIFI_AFTER_RESET:
            completed_actions.append("SSID/senha Wi-Fi configurados")

        msg = "Fluxo concluido: " + ", ".join(completed_actions) + "."
        status(f"[STATUS] {msg}", logger)
        write_result_line(model_detected, firmware_name, "SUCESSO", msg)
        emit_progress(
            progress_callback,
            "finish",
            "done",
            msg,
            model=model_detected,
            firmware=firmware_name,
            result="SUCESSO",
        )
        return 0

    except Exception as exc:
        status(f"[ERRO] {exc}", logger)
        if not isinstance(exc, UpdaterError):
            logger.exception("Erro nao tratado")

        write_result_line(model_detected, firmware_name, "FALHA", str(exc))
        emit_progress(
            progress_callback,
            "finish",
            "error",
            str(exc),
            model=model_detected,
            firmware=firmware_name,
            result="FALHA",
        )
        return 1

    finally:
        if driver:
            driver.quit()
            status("[STATUS] Navegador encerrado.", logger)


if __name__ == "__main__":
    sys.exit(run())
