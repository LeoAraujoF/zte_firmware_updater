from pathlib import Path

# Diretório base do projeto (usado para paths relativos).
BASE_DIR = Path(__file__).resolve().parent

# Conexão ao equipamento.
DEVICE_IP = "192.168.1.1"
BASE_URL = f"http://{DEVICE_IP}"

# Credenciais (edite conforme seu ambiente).
USERNAME = "multipro"
PASSWORD = "multipro"

# Selenium / navegador.
BROWSER_HEADLESS = False
PAGE_LOAD_TIMEOUT_SECONDS = 30
DEFAULT_WAIT_SECONDS = 20

# Fluxo da atualização.
PING_BEFORE_START = True
PING_TIMEOUT_SECONDS = 20
POST_UPGRADE_MAX_WAIT_SECONDS = 480
REBOOT_STABLE_PINGS_REQUIRED = 3

# Fluxo pós-upgrade (garante a sequência solicitada).
RUN_FACTORY_RESET_AFTER_UPGRADE = True
POST_RESET_MAX_WAIT_SECONDS = 420
CONFIGURE_WIFI_AFTER_RESET = True

# Credenciais para login após reset de fábrica.
# Fallback para modelos não mapeados.
POST_RESET_USERNAME = "multipro"
POST_RESET_PASSWORD = "multipro"

# Credenciais pós-reset por modelo.
# Nota: aceitamos H3601P como alias de H3601PE.
POST_RESET_USERNAME_BY_MODEL = {
    "F6600P": "multipro",
    "F6600": "multipro",
    "H3601PE": "multipro",
    "H3601P": "multipro",
}
POST_RESET_PASSWORD_BY_MODEL = {
    "F6600P": "Multi0",
    "F6600": "Multi0",
    "H3601PE": "Multi3601",
    "H3601P": "Multi3601",
}

# Extensões válidas de firmware.
FIRMWARE_EXTENSIONS = {".bin", ".img"}

# Reset por arquivo (quando a interface exige upload de arquivo para restaurar).
RESET_USES_FILE = True
RESET_FILE_EXTENSIONS = {".bin", ".cfg", ".conf", ".xml", ".img"}

# Pastas de arquivo de reset por modelo.
RESET_FILE_DIRECTORY_BY_MODEL = {
    "H3601PE": BASE_DIR / "reset_files" / "H3601PE",
    "F6600P": BASE_DIR / "reset_files" / "F6600P",
    "F6600": BASE_DIR / "reset_files" / "F6600",
}

# Opcional: defina um arquivo específico de reset por modelo.
PREFERRED_RESET_FILE_BY_MODEL = {
    "H3601PE": "PRESET_ZXHN_H3601P.bin",
    "F6600P": "PRESET_ZXHN_F6600P.bin",
    "F6600": "PRESET_ZXHN_F6600.bin",
}

# Pastas de firmware por modelo.
FIRMWARE_DIRECTORY_BY_MODEL = {
    "H3601PE": BASE_DIR / "firmwares" / "H3601PE",
    "F6600P": BASE_DIR / "firmwares" / "F6600P",
    "F6600": BASE_DIR / "firmwares" / "F6600",
}

# Opcional: defina um arquivo específico para cada modelo.
# Exemplo: "H3601PE": "H3601PE_V1.0.2.bin"
PREFERRED_FIRMWARE_FILE_BY_MODEL = {
    "H3601PE": "ATUALIZACAO_ZXHN_H3601P_P10.bin",
    "F6600P": "ATUALIZACAO_ZXHN_F6600P_P6N34.bin",
    "F6600": "",  # Defina o nome do arquivo de firmware do F6600 aqui
}

# Se True, impede atualizar para versão menor quando for possível inferir versão atual e alvo.
BLOCK_POSSIBLE_DOWNGRADE = True

# Configuração Wi-Fi a ser aplicada após reset.
WIFI_SSID_24G = "SUPER CABO"
WIFI_PASSWORD_24G = "Ss@12345"
WIFI_CONFIGURE_5G = True
WIFI_SSID_5G = "SUPER CABO"
WIFI_PASSWORD_5G = "Ss@12345"

# Keywords para reconhecer modelo no HTML após login.
# IMPORTANTE: a ordem importa! Modelos mais especificos devem vir ANTES dos mais genericos.
# Ex: "F6600P" deve ser verificado antes de "F6600", pois "F6600" e substring de "F6600P".
MODEL_KEYWORDS = {
    "H3601PE": ["H3601PE", "H3601P", "H3601", "ZXHN H3601PE", "ZXHN H3601P"],
    "F6600P": ["F6600P", "ZXHN F6600P"],
    "F6600": ["F6600", "ZXHN F6600"],
}

# Locators comuns (fallback). Ajuste conforme o HTML real do equipamento.
# Formato: (estratégia, valor), onde estratégia pode ser: id, name, css, xpath
GLOBAL_LOCATORS = {
    "username": [
        ("id", "Frm_Username"),
        ("name", "Username"),
        ("name", "username"),
        ("id", "txt_Username"),
        ("css", "input[type='text'][name*='user' i]"),
        ("css", "input[type='text'][id*='user' i]"),
    ],
    "password": [
        ("id", "Frm_Password"),
        ("name", "Password"),
        ("name", "password"),
        ("id", "txt_Password"),
        ("css", "input[type='password'][name*='pass' i]"),
        ("css", "input[type='password'][id*='pass' i]"),
    ],
    "login_button": [
        ("id", "LoginId"),
        ("id", "btnLogin"),
        ("name", "Login"),
        ("css", "button[type='submit']"),
        ("css", "input[type='submit']"),
        ("xpath", "//button[contains(translate(.,'LOGINENTRAR','loginentrar'),'login') or contains(translate(.,'LOGINENTRAR','loginentrar'),'entrar') ]"),
        ("xpath", "//input[@type='button' or @type='submit'][contains(translate(@value,'LOGINENTRAR','loginentrar'),'login') or contains(translate(@value,'LOGINENTRAR','loginentrar'),'entrar')]"),
    ],
    "login_error": [
        ("id", "erroInfo"),
        ("css", ".error"),
        ("css", ".alert-danger"),
        ("xpath", "//*[contains(translate(.,'INVALIDAUSUARIOINCORRETO','invalidausuarioincorreto'),'invalid') or contains(translate(.,'INVALIDAUSUARIOINCORRETO','invalidausuarioincorreto'),'incorreto')]"),
    ],
    "model_text": [
        ("id", "pdtVer"),
        ("id", "DeviceName"),
        ("id", "modelName"),
        ("id", "ProductName"),
        ("css", "span#pdtVer"),
        ("css", "span#DeviceName"),
        ("css", "span#modelName"),
        ("xpath", "//*[contains(.,'Model') or contains(.,'Modelo')]"),
    ],
    "current_firmware_text": [
        ("id", "SoftVersion"),
        ("id", "FirmwareVersion"),
        ("xpath", "//*[contains(translate(.,'FIRMWARESOFTWAREVERSAOVERSION','firmwaresoftwareversaoversion'),'version')]")
    ],
    "upgrade_urls": [
        "/?_type=menuView&_tag=firmwareUpgr&Menu3Location=0&_={ts}",
        "/#/maintenance/upgrade",
        "/maintenance/upgrade",
        "/cgi-bin/luci/admin/system/flashops",
    ],
    "upgrade_warmup_urls": [
        "/?_type=menuData&_tag=firewall_homepage_lua.lua&_={ts}",
        "/?_type=menuData&_tag=wlan_homepage_lua.lua&InstNum=5&_={ts}",
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
        "/?_type=menuView&_tag=statusMgr&Menu3Location=0&_={ts}",
        "/?_type=menuData&_tag=devmgr_statusmgr_lua.lua&_={ts}",
        "/?_type=menuView&_tag=rebootAndReset&Menu3Location=0&_={ts}",
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
    ],
    "upgrade_post_urls": [
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
    ],
    "upgrade_menu": [
        ("xpath", "//a[contains(translate(.,'UPGRADEFIRMWAREATUALIZACAO','upgradefirmwareatualizacao'),'upgrade') or contains(translate(.,'UPGRADEFIRMWAREATUALIZACAO','upgradefirmwareatualizacao'),'firmware') or contains(translate(.,'UPGRADEFIRMWAREATUALIZACAO','upgradefirmwareatualizacao'),'atualiza')]"),
        ("xpath", "//span[contains(translate(.,'UPGRADEFIRMWAREATUALIZACAO','upgradefirmwareatualizacao'),'upgrade') or contains(translate(.,'UPGRADEFIRMWAREATUALIZACAO','upgradefirmwareatualizacao'),'firmware')]")
    ],
    "firmware_input": [
        ("id", "filename"),
        ("name", "filename"),
        ("name", "file"),
        ("css", "input[type='file']"),
    ],
    "upgrade_button": [
        ("id", "btnUpgrade"),
        ("id", "Upgrade"),
        ("name", "upgrade"),
        ("css", "button#btnUpgrade"),
        ("css", "button[name='upgrade']"),
        ("xpath", "//button[contains(translate(.,'UPGRADEUPDATEATUALIZAR','upgradeupdateatualizar'),'upgrade') or contains(translate(.,'UPGRADEUPDATEATUALIZAR','upgradeupdateatualizar'),'update') or contains(translate(.,'UPGRADEUPDATEATUALIZAR','upgradeupdateatualizar'),'atualizar')]")
    ],
    "confirm_button": [
        ("css", "button.btn-primary"),
        ("xpath", "//button[contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'ok') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'confirm') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'yes') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'sim')]")
    ],
    "reset_urls": [
        "/?_type=menuView&_tag=ConfigMgr&Menu3Location=509&_={ts}",
        "/#/maintenance/reset",
        "/maintenance/reset",
    ],
    "reset_warmup_urls": [
        "/?_type=menuData&_tag=firewall_homepage_lua.lua&_={ts}",
        "/?_type=menuData&_tag=wlan_homepage_lua.lua&InstNum=5&_={ts}",
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
        "/?_type=menuView&_tag=statusMgr&Menu3Location=0&_={ts}",
        "/?_type=menuData&_tag=devmgr_statusmgr_lua.lua&_={ts}",
        "/?_type=menuView&_tag=rebootAndReset&Menu3Location=0&_={ts}",
    ],
    "reset_post_urls": [
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
    ],
    "reset_menu": [
        ("xpath", "//a[contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'factory') or contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'restore') or contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'reset') or contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'padrao')]"),
        ("xpath", "//span[contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'factory') or contains(translate(.,'RESETRESTOREFACTORYDEFAULTPADRAO','resetrestorefactorydefaultpadrao'),'reset')]"),
    ],
    "reset_button": [
        ("id", "btnRestoreFactory"),
        ("id", "btnFactoryReset"),
        ("name", "FactoryReset"),
        ("name", "restore_default"),
        ("xpath", "//button[contains(translate(.,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'factory') or contains(translate(.,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'restore') or contains(translate(.,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'reset') or contains(translate(.,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'padrao')]"),
        ("xpath", "//input[@type='button' or @type='submit'][contains(translate(@value,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'factory') or contains(translate(@value,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'restore') or contains(translate(@value,'RESTORERESETFACTORYDEFAULTPADRAO','restoreresetfactorydefaultpadrao'),'reset')]"),
    ],
    "reset_confirm_button": [
        ("css", "button.btn-primary"),
        ("xpath", "//button[contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'ok') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'confirm') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'yes') or contains(translate(.,'OKCONFIRMYESSIM','okconfirmyessim'),'sim')]"),
    ],
    "reset_file_input": [
        ("id", "restoreFile"),
        ("id", "filename"),
        ("name", "restoreFile"),
        ("name", "file"),
        ("css", "input[type='file']"),
    ],
    "reset_upload_button": [
        ("id", "btnRestore"),
        ("id", "btnImport"),
        ("id", "btnApply"),
        ("name", "restore"),
        ("name", "import"),
        ("xpath", "//button[contains(translate(.,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'restore') or contains(translate(.,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'import') or contains(translate(.,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'apply') or contains(translate(.,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'enviar')]"),
        ("xpath", "//input[@type='button' or @type='submit'][contains(translate(@value,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'restore') or contains(translate(@value,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'import') or contains(translate(@value,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'apply') or contains(translate(@value,'RESTOREIMPORTAPPLYENVIAR','restoreimportapplyenviar'),'enviar')]"),
    ],
    "wifi_urls": [
        "/?_type=menuView&_tag=wlanBasic&Menu3Location=0&_={ts}",
        "/#/network/wlan",
        "/network/wlan",
    ],
    "wifi_warmup_urls": [
        "/?_type=menuData&_tag=firewall_homepage_lua.lua&_={ts}",
        "/?_type=menuData&_tag=wlan_homepage_lua.lua&InstNum=5&_={ts}",
        "/?_type=hiddenData&_tag=sntp_data&_={ts}",
        "/?_type=menuView&_tag=localNetStatus&Menu3Location=0&_={ts}",
        "/?_type=menuData&_tag=status_lan_info_lua.lua&_={ts}",
    ],
    "wifi_post_urls": [
        "/?_type=menuData&_tag=wlan_wlanbasiconoff_lua.lua&_={ts}",
        "/?_type=menuData&_tag=wlan_wlansssidconf_lua.lua&_={ts}",
        "/?_type=menuData&_tag=wlan_wlansssidconf_lua.lua&_={ts}",
    ],
    "wifi_menu": [
        ("xpath", "//a[contains(translate(.,'WIFIWIRELESSWLANSSID','wifiwirelesswlanssid'),'wifi') or contains(translate(.,'WIFIWIRELESSWLANSSSID','wifiwirelesswlansssid'),'wlan') or contains(translate(.,'WIFIWIRELESSWLANSSSID','wifiwirelesswlansssid'),'wireless') or contains(translate(.,'WIFIWIRELESSWLANSSSID','wifiwirelesswlansssid'),'ssid')]"),
        ("xpath", "//span[contains(translate(.,'WIFIWIRELESSWLANSSSID','wifiwirelesswlansssid'),'wifi') or contains(translate(.,'WIFIWIRELESSWLANSSSID','wifiwirelesswlansssid'),'wlan')]"),
    ],
    "wifi_ssid_24": [
        ("id", "SSID_name"),
        ("id", "wl_ssid"),
        ("name", "ssid"),
        ("name", "wl_ssid"),
        ("css", "input[name*='ssid' i]"),
    ],
    "wifi_password_24": [
        ("id", "WPAKey"),
        ("id", "wl_wpa_psk"),
        ("name", "wpa_key"),
        ("name", "wl_wpa_psk"),
        ("css", "input[type='password'][name*='key' i]"),
        ("css", "input[type='password'][name*='pass' i]"),
    ],
    "wifi_ssid_5": [
        ("id", "SSID_name_5g"),
        ("name", "ssid_5g"),
        ("css", "input[name*='ssid5' i]"),
    ],
    "wifi_password_5": [
        ("id", "WPAKey_5g"),
        ("name", "wpa_key_5g"),
        ("css", "input[type='password'][name*='5g' i]"),
    ],
    "wifi_apply_button": [
        ("id", "Btn_apply"),
        ("id", "btnApply"),
        ("name", "Apply"),
        ("xpath", "//button[contains(translate(.,'APPLYSAVEGUARDAR','applysaveguardar'),'apply') or contains(translate(.,'APPLYSAVEGUARDAR','applysaveguardar'),'save') or contains(translate(.,'APPLYSAVEGUARDAR','applysaveguardar'),'guardar')]"),
        ("xpath", "//input[@type='button' or @type='submit'][contains(translate(@value,'APPLYSAVEGUARDAR','applysaveguardar'),'apply') or contains(translate(@value,'APPLYSAVEGUARDAR','applysaveguardar'),'save') or contains(translate(@value,'APPLYSAVEGUARDAR','applysaveguardar'),'guardar')]"),
    ],
}

# Configurações por modelo. Sobrescreva/adicione locators conforme necessário.
MODEL_PROFILES = {
    "H3601PE": {
        "upgrade_urls": [
            "/?_type=menuView&_tag=firmwareUpgr&Menu3Location=0&_={ts}",
        ],
        "upgrade_menu": [],
        "upgrade_warmup_urls": [],
        "firmware_input": [],
        "upgrade_button": [],
        "confirm_button": [],
        "reset_urls": [],
        "reset_warmup_urls": [],
        "reset_menu": [],
        "reset_button": [],
        "reset_confirm_button": [],
        "reset_file_input": [],
        "reset_upload_button": [],
        "wifi_urls": [],
        "wifi_warmup_urls": [],
        "wifi_menu": [],
        "wifi_ssid_24": [],
        "wifi_password_24": [],
        "wifi_ssid_5": [],
        "wifi_password_5": [],
        "wifi_apply_button": [],
        "model_text": [],
        "current_firmware_text": [],
    },
    "F6600P": {
        "upgrade_urls": [
            "/?_type=menuView&_tag=firmwareUpgr&Menu3Location=0&_={ts}",
            "/#/maintenance/upgrade",
        ],
        "upgrade_menu": [],
        "upgrade_warmup_urls": [],
        "firmware_input": [],
        "upgrade_button": [],
        "confirm_button": [],
        "reset_urls": [],
        "reset_warmup_urls": [],
        "reset_menu": [],
        "reset_button": [],
        "reset_confirm_button": [],
        "reset_file_input": [],
        "reset_upload_button": [],
        "wifi_urls": [],
        "wifi_warmup_urls": [],
        "wifi_menu": [],
        "wifi_ssid_24": [],
        "wifi_password_24": [],
        "wifi_ssid_5": [],
        "wifi_password_5": [],
        "wifi_apply_button": [],
        "model_text": [],
        "current_firmware_text": [],
    },
    "F6600": {
        "upgrade_urls": [
            "/?_type=menuView&_tag=firmwareUpgr&Menu3Location=0&_={ts}",
        ],
        "upgrade_menu": [],
        "upgrade_warmup_urls": [],
        "firmware_input": [],
        "upgrade_button": [],
        "confirm_button": [],
        "reset_urls": [],
        "reset_warmup_urls": [],
        "reset_menu": [],
        "reset_button": [],
        "reset_confirm_button": [],
        "reset_file_input": [],
        "reset_upload_button": [],
        "wifi_urls": [],
        "wifi_warmup_urls": [],
        "wifi_menu": [],
        "wifi_ssid_24": [],
        "wifi_password_24": [],
        "wifi_ssid_5": [],
        "wifi_password_5": [],
        "wifi_apply_button": [],
        "model_text": [],
        "current_firmware_text": [],
    },
}

# Diretório de logs.
LOG_DIR = BASE_DIR / "logs"

# Dashboard web local.
DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 5000
