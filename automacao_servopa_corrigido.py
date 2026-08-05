import os
import logging
import time
import shutil
import re
from datetime import datetime
from collections import defaultdict
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.common.exceptions import (
    WebDriverException,
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
    InvalidSessionIdException,
)
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from locators import (
    ServopaLocators,
    ServopaGroupLocators,
    ServopaLanceLocators,
)
from pdf_parser import extract_canonical_cota, parse_cota_from_filename, verificar_e_corrigir_nomes_pdf

class CaptchaDetectedException(Exception):
    """Exceção customizada para quando um CAPTCHA é detectado."""
    pass

class InvalidCredentialsException(Exception):
    """Exceção customizada para erro de login por credenciais inválidas."""
    pass

def setup_logging():
    """Configura o sistema de logging para o projeto com handlers separados e console mais visual."""
    # Formatter para arquivos (limpo, sem ANSI)
    file_formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

    # Handlers de arquivo
    general_handler = logging.FileHandler("automacao.log", mode="a", encoding="utf-8")
    general_handler.setLevel(logging.INFO)
    general_handler.setFormatter(file_formatter)

    erros_file = os.getenv("ERROS_FILE", "erros_lances.txt")
    error_handler = logging.FileHandler(erros_file, mode="a", encoding="utf-8")
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_formatter)

    # Handler de console com formatação simples e horário curto
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.INFO)
    stream_formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    stream_handler.setFormatter(stream_formatter)

    logging.basicConfig(level=logging.INFO, handlers=[general_handler, error_handler, stream_handler], force=True)

from dotenv import load_dotenv

load_dotenv(override=True)

# Carregar variáveis de ambiente
def _get_normalized_path(env_var):
    path = os.getenv(env_var)
    if path:
        return os.path.normpath(path)
    return None

def flush_log_handlers():
    """Efetua flush em todos os handlers configurados no logger raiz, de forma segura."""
    try:
        logger = logging.getLogger()
        for h in getattr(logger, 'handlers', []) or []:
            try:
                if hasattr(h, 'flush'):
                    h.flush()
            except Exception:
                pass
    except Exception:
        pass

CPF_CNPJ = os.getenv("CPF_CNPJ")
SENHA = os.getenv("SENHA")
SERVOPA_URL = os.getenv("SERVOPA_URL")
SERVOPA_LANCES_URL = os.getenv("SERVOPA_LANCES_URL", "https://www.consorcioservopa.com.br/vendas/lances")
ERROS_FILE = os.getenv("ERROS_FILE", "erros_lances.txt")
LANCE_LIVRE_PERCENTUAL = os.getenv("LANCE_LIVRE_PERCENTUAL", "40")
LANCE_LIVRE_DESCONTAR_CARTA = os.getenv("LANCE_LIVRE_DESCONTAR_CARTA", "30")
GECKODRIVER_PATH = _get_normalized_path("GECKODRIVER_PATH")
FIREFOX_PROFILE_PATH = _get_normalized_path("FIREFOX_PROFILE_PATH")
DOWNLOAD_DIR = _get_normalized_path("DOWNLOAD_DIR")
FIREFOX_BINARY_PATH = _get_normalized_path("FIREFOX_BINARY_PATH")
# Pasta base onde os PDFs de cada consultor são salvos (Lances/{consultor}/...).
# Relativa por padrão (uso local/Tkinter, igual sempre foi). A camada web
# (web/config.py) propaga um caminho ABSOLUTO aqui antes de importar este
# módulo, para respeitar DATA_DIR (necessário com volume persistente em Docker).
LANCES_BASE_DIR = os.getenv("LANCES_DIR") or "Lances"

def get_driver(download_dir=None, display=None, firefox_profile_path=None, headless=None):
    """Configura e retorna uma instância do WebDriver do Firefox.

    Parâmetros opcionais permitem uso concorrente (multi-job) sem depender de globais:
    - download_dir: pasta de downloads exclusiva do job (default: DOWNLOAD_DIR do .env).
    - display: string tipo ':101' para direcionar o Firefox a um display X virtual
      específico (usado pela camada web para permitir visualização ao vivo por job).
      É passado via env do subprocesso do geckodriver (não via os.environ global,
      que vazaria entre threads concorrentes).
    - firefox_profile_path: sobrescreve o perfil do Firefox a usar (ex.: slot de um
      pool de perfis, para permitir N Firefox simultâneos sem conflito de lock).
    - headless: força modo headless (True/False). Default: headless quando não há
      'display' explícito (uso servidor sem VNC); com 'display' definido, roda "com
      cabeça" dentro do display virtual para poder ser observado via VNC.
    """
    resolved_download_dir = download_dir or DOWNLOAD_DIR
    resolved_profile_path = firefox_profile_path if firefox_profile_path is not None else FIREFOX_PROFILE_PATH
    resolved_headless = headless if headless is not None else (display is None and not resolved_profile_path)

    logging.info("Configurando instância do WebDriver...")
    if not all([GECKODRIVER_PATH, resolved_download_dir, FIREFOX_BINARY_PATH]):
        raise ValueError("Variáveis de ambiente essenciais (GECKODRIVER_PATH, DOWNLOAD_DIR, FIREFOX_BINARY_PATH) não definidas no .env")

    os.makedirs(resolved_download_dir, exist_ok=True)

    options = Options()
    options.binary_location = FIREFOX_BINARY_PATH
    if resolved_profile_path:
        logging.info(f"Usando perfil do Firefox: {resolved_profile_path}")
        options.add_argument("-profile")
        options.add_argument(resolved_profile_path)
    if resolved_headless:
        options.add_argument("-headless")

    options.set_preference("browser.download.folderList", 2)
    options.set_preference("browser.download.dir", os.path.abspath(resolved_download_dir))
    options.set_preference("browser.download.useDownloadDir", True)
    options.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/pdf")
    options.set_preference("pdfjs.disabled", True)
    options.set_preference("network.cookie.sameSite.laxByDefault", False)
    options.set_preference("network.cookie.sameSite.noneRequiresSecure", False)

    service_env = None
    if display:
        logging.info(f"Direcionando WebDriver para o display virtual: {display}")
        service_env = {**os.environ, "DISPLAY": display}
    service = Service(GECKODRIVER_PATH, env=service_env)
    try:
        driver = webdriver.Firefox(service=service, options=options)
        logging.info("WebDriver do Firefox iniciado com sucesso.")
        return driver
    except WebDriverException as e:
        logging.error(f"Falha ao iniciar o WebDriver: {e}")
        raise

# --- Funções de Apoio Robustas ---

def remover_loading(driver, total_timeout=4, interval=1):
    """Tenta remover o overlay 'pace-active' repetidamente até um timeout."""
    logging.info("Removendo tela de loading ('pace-active')...")
    end_time = time.time() + total_timeout
    
    while time.time() < end_time:
        try:
            # Tenta remover e depois verifica se ainda existe.
            driver.execute_script("document.querySelector('.pace-active')?.remove();")
            
            # Verifica se o elemento desapareceu. Usamos um wait curto.
            WebDriverWait(driver, 0.5).until_not(
                EC.presence_of_element_located((By.CLASS_NAME, "pace-active"))
            )
            logging.info("Tela de loading removida com sucesso.")
            time.sleep(0.4)  # Pequena pausa para a UI atualizar
            return
        except TimeoutException:
            # O elemento ainda está lá. O loop vai continuar.
            logging.info("Loading ainda presente, tentando novamente...")
            time.sleep(interval)
        except Exception as e:
            logging.warning(f"Exceção inesperada ao remover loading: {e}")
            time.sleep(interval)
    
    logging.warning("A tela de loading ('pace-active') persistiu após o tempo limite.")

def save_debug_artifacts(driver, base_dir, basename):
    """Salva screenshot (.png) e HTML (.html) para depuração inesperada."""
    try:
        os.makedirs(base_dir, exist_ok=True)
        png_path = os.path.join(base_dir, f"{basename}.png")
        html_path = os.path.join(base_dir, f"{basename}.html")
        try:
            driver.save_screenshot(png_path)
            logging.info(f"Screenshot de depuração salvo em: {png_path}")
        except Exception as e:
            logging.error(f"Não foi possível salvar screenshot: {e}")
        try:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(driver.page_source or "")
            logging.info(f"HTML de depuração salvo em: {html_path}")
        except Exception as e:
            logging.error(f"Não foi possível salvar HTML de depuração: {e}")
    except Exception as e:
        logging.error(f"Falha ao preparar diretório de depuração: {e}")

def log_separator(char="-", width=60):
    logging.info(char * width)

def log_banner(title: str):
    """Imprime um banner visual no console e também claro no arquivo de log."""
    line = "=" * max(40, len(title) + 10)
    logging.info(line)
    logging.info(f"  {title}")
    logging.info(line)

def _read_text_fast(driver, css_selector, total_timeout=1.2, interval=0.2):
    """Lê rapidamente textContent de um seletor CSS via JS com polling curto.

    Retorna string (pode ser vazia) ou None se não existir dentro do timeout.
    """
    end = time.time() + total_timeout
    while time.time() < end:
        try:
            script = (
                "var el = document.querySelector(arguments[0]);"
                "return el ? (el.textContent || '').trim() : null;"
            )
            txt = driver.execute_script(script, css_selector)
            if txt is not None:
                return txt
        except Exception:
            pass
        time.sleep(interval)
    return None

def check_for_captcha(driver):
    """Verifica proativamente por CAPTCHA e lança uma exceção customizada."""
    try:
        WebDriverWait(driver, 2).until(EC.visibility_of_element_located(ServopaLocators.CAPTCHA))
        raise CaptchaDetectedException("CAPTCHA detectado na página.")
    except TimeoutException:
        pass

def aguardar_download_concluir(download_path, timeout=90):
    """Aguarda a conclusão do download de um arquivo PDF, verificando a estabilidade do tamanho."""
    logging.info(f"Monitorando pasta de downloads: {download_path}")
    start_time = time.time()
    time.sleep(2) # Espera inicial para o arquivo .part ser criado
    while time.time() - start_time < timeout:
        files = [f for f in os.listdir(download_path) if f.endswith(".pdf") and not f.endswith(".part")]
        if files:
            pdf_file = files[0]
            file_path = os.path.join(download_path, pdf_file)
            logging.info(f"Arquivo PDF '{pdf_file}' encontrado. Verificando estabilidade...")
            last_size = -1
            stable_count = 0
            stable_threshold = 3
            while time.time() - start_time < timeout:
                try:
                    current_size = os.path.getsize(file_path)
                    if current_size == last_size and current_size > 0:
                        stable_count += 1
                        if stable_count >= stable_threshold:
                            logging.info(f"Download do '{pdf_file}' concluído e estável.")
                            return pdf_file
                    else:
                        stable_count = 0
                    last_size = current_size
                except FileNotFoundError:
                    time.sleep(1)
                    continue
                time.sleep(1)
            raise TimeoutException(f"Tempo esgotado esperando a estabilização do arquivo '{pdf_file}'.")
        time.sleep(1)
    raise TimeoutException("Nenhum arquivo PDF apareceu na pasta de downloads.")

def aguardar_pdf_aparecer(download_path, timeout=4):
    """Verifica rapidamente se algum PDF apareceu na pasta de downloads.

    Retorna o nome do arquivo (string) se encontrado dentro do timeout; caso contrário, None.
    Não verifica estabilidade do tamanho, apenas presença.
    """
    logging.info(f"Verificação rápida por PDF (até {timeout}s) em: {download_path}")
    start = time.time()
    while time.time() - start < timeout:
        files = [f for f in os.listdir(download_path) if f.endswith('.pdf') and not f.endswith('.part')]
        if files:
            logging.info(f"PDF detectado rapidamente: {files[0]}")
            return files[0]
        time.sleep(0.3)
    return None

def sanitizar_nome_arquivo(nome):
    """Remove caracteres inválidos de um nome de arquivo."""
    return re.sub(r'[\\/:*?"<>|]', '_', nome)

def find_element(driver, by, value, timeout=10):
    """Busca um elemento, esperando explicitamente que ele esteja VISÍVEL."""
    try:
        return WebDriverWait(driver, timeout).until(EC.visibility_of_element_located((by, value)))
    except TimeoutException:
        logging.warning(f"Elemento não ficou visível: {by}={value} dentro de {timeout}s.")
        return None

def click_element(driver, by, value, timeout=10):
    """Tenta clicar em um elemento, priorizando JavaScript por ser mais robusto contra interceptações."""
    try:
        element = WebDriverWait(driver, timeout).until(EC.presence_of_element_located((by, value)))
        driver.execute_script("arguments[0].click();", element)
        return True
    except Exception as e:
        logging.error(f"Falha crítica ao clicar no elemento {value} via JavaScript: {e}")
        return False

def click_first_available(driver, locators, timeout_each=6):
    """Tenta clicar no primeiro seletor que funcionar, com logs detalhados.

    locators: lista de tuplas (By, value)
    """
    for (by, value) in locators:
        logging.info(f"Tentando clicar no controle: by={by}, value={value}")
        try:
            element = WebDriverWait(driver, timeout_each).until(EC.element_to_be_clickable((by, value)))
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            except Exception:
                pass
            try:
                driver.execute_script("arguments[0].click();", element)
                time.sleep(0.2)
                return True
            except Exception as e_js:
                logging.warning(f"Clique via JS falhou para {value}: {e_js}")
                try:
                    element.click()
                    time.sleep(0.2)
                    return True
                except Exception as e_native:
                    logging.warning(f"Clique nativo falhou para {value}: {e_native}")
        except TimeoutException:
            logging.info(f"Controle não encontrado a tempo: {value}")
        except Exception as e:
            logging.warning(f"Falha ao preparar clique em {value}: {e}")
    logging.error("Nenhum seletor de clique funcionou dentre os fornecidos.")
    return False

def find_first_present(driver, locators, timeout_each=5):
    """Retorna o primeiro elemento PRESENTE no DOM dentre os locators informados, ou None.

    Observação: Alguns campos podem estar fora da viewport ou demorarem para ficar visíveis,
    por isso detectamos por presença e rolamos até eles antes de interagir.
    """
    for locator in locators:
        try:
            el = WebDriverWait(driver, timeout_each).until(EC.presence_of_element_located(locator))
            return el
        except Exception:
            continue
    return None
def type_text_and_verify(driver, by, value, text, timeout=10, retries=3, delay=0.2, is_password=False):
    """Preenche um campo de texto e verifica se o valor foi realmente aplicado.

    Estratégia:
    - clear + click + send_keys
    - validação por get_attribute('value'); para senha, aceita apenas comprimento>0
    - fallback: set via JavaScript e revalida
    """
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            element = WebDriverWait(driver, timeout).until(EC.visibility_of_element_located((by, value)))
        except TimeoutException as e:
            last_error = e
            logging.warning(f"Campo não visível para digitação (tentativa {attempt}/{retries}): {by}={value}")
            continue

        try:
            try:
                element.clear()
            except Exception:
                pass
            try:
                element.click()
            except Exception:
                pass
            element.send_keys(text)
            time.sleep(delay)

            current = element.get_attribute("value") or ""
            if (is_password and len(current) > 0) or (not is_password and current.strip() == str(text)):
                return True

            # Fallback por JavaScript
            try:
                driver.execute_script("arguments[0].value = arguments[1];", element, text)
                time.sleep(delay)
                current = element.get_attribute("value") or ""
                if (is_password and len(current) > 0) or (not is_password and current.strip() == str(text)):
                    return True
            except Exception as js_e:
                last_error = js_e
        except Exception as e:
            last_error = e
            logging.warning(f"Falha ao digitar no campo (tentativa {attempt}/{retries}): {e}")

    logging.error(f"Não foi possível confirmar o preenchimento do campo {value}. Último erro: {last_error}")
    return False

# --- Funções de Lógica de Negócio ---

def login(driver):
    """Realiza o login no sistema, com verificações proativas."""
    logging.info(f"Acessando URL de login: {SERVOPA_URL}")
    driver.get(SERVOPA_URL)
    remover_loading(driver)
    check_for_captcha(driver)
    logging.info("Nenhum CAPTCHA detectado. Preenchendo credenciais com verificação...")
    try:
        if not type_text_and_verify(driver, *ServopaLocators.USERNAME_FIELD, CPF_CNPJ, is_password=False):
            raise Exception("Falha ao preencher o campo CPF/CNPJ com verificação.")
        if not type_text_and_verify(driver, *ServopaLocators.PASSWORD_FIELD, SENHA, is_password=True):
            raise Exception("Falha ao preencher o campo Senha com verificação.")

        if not click_element(driver, *ServopaLocators.LOGIN_BUTTON):
            raise Exception("Falha ao clicar no botão de login.")

        # --- DEBUG LOGIN ---
        current_url = driver.current_url
        logging.info(f"DEBUG LOGIN: URL após tentativa de login: {current_url}")

        # Verifica erro explícito de credenciais
        login_error_element = find_element(driver, *ServopaLocators.LOGIN_ERROR_MESSAGE, timeout=3)
        if login_error_element:
            logging.error(f"DEBUG LOGIN: Mensagem de erro de login encontrada: {login_error_element.text}")
            raise InvalidCredentialsException("Login falhou: CPF/CNPJ ou senha inválidos!")
        else:
            logging.info("DEBUG LOGIN: Nenhuma mensagem de erro de login visível.")

        # Se o login foi bem-sucedido, o LOGOUT_BUTTON deve estar visível
        try:
            WebDriverWait(driver, 10).until(EC.visibility_of_element_located(ServopaLocators.LOGOUT_BUTTON))
            logging.info("DEBUG LOGIN: Botão de Logout visível. Login bem-sucedido.")
        except TimeoutException:
            logging.warning("DEBUG LOGIN: Botão de Logout NÃO visível após login. Possível falha ou redirecionamento inesperado.")

        logging.info("Login realizado (ou prosseguindo sem confirmação explícita de logout).")
        remover_loading(driver)
        return True
    except InvalidCredentialsException:
        # Propaga para permitir retentativas controladas no chamador
        raise
    except Exception as e:
        logging.error("Falha durante o preenchimento do login ou na confirmação.")
        check_for_captcha(driver)
        raise e

def _navegar_e_buscar_cota(driver, cota_info):
    """Navega via menus até a tela de busca e preenche os dados da cota."""
    grupo, cota, digito = cota_info['grupo'], cota_info['cota'], cota_info['digito']
    logging.info(f"Navegando via menu para a busca da cota {grupo}/{cota}-{digito}")

    # Clica no menu "Ferramentas Admin" - seletor robusto do script antigo
    if not click_element(driver, By.XPATH, "//a[contains(., 'Ferramentas Admin')]"):
        raise Exception("Falha ao clicar no menu 'Ferramentas Admin'")
    remover_loading(driver)

    # Clica no submenu "Buscar" - seletor robusto do script antigo
    if not click_element(driver, By.XPATH, "//a[@href='https://www.consorcioservopa.com.br/vendas/buscar']"):
        raise Exception("Falha ao clicar no submenu 'Buscar'")
    remover_loading(driver)

    # Preenche o formulário de busca
    logging.info(f"Preenchendo busca para Grupo: {grupo}, Cota: {cota}, Dígito: {digito}")
    find_element(driver, *ServopaGroupLocators.GROUP_INPUT).send_keys(grupo)
    find_element(driver, *ServopaGroupLocators.COTA_INPUT).send_keys(cota)
    find_element(driver, *ServopaGroupLocators.DIGITO_INPUT).send_keys(digito)

    logging.info("Clicando no botão de busca...")
    if not click_element(driver, *ServopaGroupLocators.SEARCH_GROUP_BUTTON):
        raise Exception("Falha ao clicar no botão de busca.")
    
    remover_loading(driver)
    logging.info("Busca realizada. Aguardando resultados...")
    return True

def run_automation_for_cota(driver, cota_info, consultor, download_dir=None):
    """Orquestra o fluxo completo para uma única cota."""
    download_dir = download_dir or DOWNLOAD_DIR
    grupo, cota, digito = cota_info['grupo'], cota_info['cota'], cota_info['digito']
    log_banner(f"COTA {grupo}.{cota}-{digito}")
    try:
        _navegar_e_buscar_cota(driver, cota_info)

        logging.info("Procurando pela tabela de resultados...")
        result_body = WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.XPATH, "//tbody")))
        rows = result_body.find_elements(By.XPATH, ".//tr[@onclick]")
        logging.info(f"{len(rows)} linha(s) de resultado encontradas.")
        if not rows:
            return 'ERRO_BENIGNO', "Cota não encontrada na busca."

        cota_ativa_encontrada = False
        for i, row in enumerate(rows):
            logging.info(f"Verificando linha {i+1}...")
            cells = row.find_elements(By.TAG_NAME, "td")
            if len(cells) >= 8:
                status_text = cells[7].text.strip().upper()
                logging.info(f"Status encontrado: '{status_text}'")
                if status_text == "ATIVO":
                    logging.info(f"Cota ATIVA encontrada. Clicando na linha...")
                    driver.execute_script("arguments[0].click();", row)
                    cota_ativa_encontrada = True
                    break
        
        if not cota_ativa_encontrada:
            return 'ERRO_BENIGNO', "Nenhuma cota com status 'ATIVO' foi encontrada."

        remover_loading(driver)
        log_separator()
        logging.info("[NAVEGAÇÃO] Abrindo a página de lances diretamente pela URL (go to)...")
        try:
            driver.get(SERVOPA_LANCES_URL)
        except WebDriverException as nav_e:
            logging.error(f"Falha ao navegar para a página de lances: {nav_e}")
            return 'ERRO_CRITICO', f"Navegação para página de lances falhou: {nav_e}"

        check_for_captcha(driver)

        # NOVA LÓGICA DE ESPERA INTELIGENTE
        logging.info("Aguardando a página de lances carregar (estado de sucesso ou de erro)...")
        try:
            # Espera pelo primeiro indicador de que a página carregou, seja sucesso ou erro.
            WebDriverWait(driver, 15).until(
                lambda d: find_element(d, By.CLASS_NAME, "tab-switcher", timeout=1) or \
                          find_element(d, *ServopaLanceLocators.LANCE_ERROR_BLOCK, timeout=1)
            )
            logging.info("Página de lances apresentou um estado estável (sucesso ou erro).")
            
            # Agora que a página está estável, fazemos uma remoção rápida do loading, se houver.
            remover_loading(driver, total_timeout=2)

            # Agora verificamos QUAL estado é.
            # Se o bloco de erro existe, sabemos que falhou.
            error_block = find_element(driver, *ServopaLanceLocators.LANCE_ERROR_BLOCK, timeout=0.5)
            if error_block:
                error_text = (error_block.text or "").replace("Erro", "").strip()
                logging.info(f"Encontrado erro de negócio na página de lances: '{error_text}'")
                
                if 'contemplada' in error_text.lower():
                    return 'ERRO_BENIGNO', "Cota já está contemplada."
                if 'cancelado' in error_text.lower():
                    return 'ERRO_BENIGNO', "Extrato da cota está cancelado."
                
                return 'ERRO_BENIGNO', f"Erro na página de lances: {error_text}"

            # Se não há bloco de erro, a página carregou com sucesso.
            logging.info("Página de lances carregada com sucesso (formulário visível).")

        except TimeoutException:
            # Se NEM o formulário NEM o bloco de erro apareceram, aí é um erro crítico.
            logging.error("Página de lances não carregou nenhum estado reconhecível (nem formulário, nem erro).")
            save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}-lances-load")
            return 'ERRO_CRITICO', "Página de lances não carregou corretamente." 
        
        logging.info("Verificando a existência de 'Lance Fidelidade'...")
        if find_element(driver, *ServopaLanceLocators.LANCE_FIDELIDADE_TAB, timeout=2):
            return 'ERRO_BENIGNO', "A cota possui Lance Fidelidade e não pode ser processada."

        # Detecta tipo pelo TAB ativo, evitando confundir campos ocultos
        log_separator()
        logging.info("[TIPO] Determinando tipo de lance pelo TAB ativo...")
        tab_ativo = find_element(driver, *ServopaLanceLocators.LANCE_ACTIVE_TAB, timeout=6)
        tipo_tab = (tab_ativo.text or tab_ativo.get_attribute('textContent') or '').strip().upper() if tab_ativo else ''
        data_lance = tab_ativo.get_attribute('data-lance').upper() if (tab_ativo and tab_ativo.get_attribute('data-lance')) else ''

        is_livre = (data_lance == 'L') or ('LIVRE' in tipo_tab)
        if is_livre:
            # VERIFICAÇÃO ULTRA-RÁPIDA ANTES DE QUALQUER AÇÃO
            logging.info("[TIPO] TAB ativo indica Lance Livre. Verificando pré-condições de formulário...")
            if find_element(driver, *ServopaLanceLocators.LANCE_EMBUTIDO_OPTIONS_CONTAINER, timeout=1.5):
                logging.warning("Opção de lance com/sem embutido encontrada. A automação não pode prosseguir com esta cota.")
                return 'ERRO_BENIGNO', "Escolher Ofertar Com ou Sem Embutido"

            logging.info("Pré-condições OK. Preenchendo percentual (40) e descontar carta (30)...")
            # Preencher Percentual (usar inputs VISÍVEIS)
            ok_percent = False
            for locator in [ServopaLanceLocators.LANCE_LIVRE_PERCENTUAL_INPUT, ServopaLanceLocators.LANCE_LIVRE_PERCENTUAL_INPUT_ALT]:
                el = find_element(driver, *locator, timeout=4)
                if el is not None and type_text_and_verify(driver, *locator, LANCE_LIVRE_PERCENTUAL, is_password=False):
                    ok_percent = True
                    break
            if not ok_percent:
                save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}-preencher-percentual")
                return 'ERRO_CRITICO', "Falha ao preencher o campo de Percentual do Lance Livre."

            # Preencher Descontar Carta (VISÍVEL)
            el_desc = find_element(driver, *ServopaLanceLocators.LANCE_LIVRE_DESCONTAR_INPUT, timeout=4)
            if el_desc is None or not type_text_and_verify(driver, *ServopaLanceLocators.LANCE_LIVRE_DESCONTAR_INPUT, LANCE_LIVRE_DESCONTAR_CARTA, is_password=False):
                save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}-preencher-descontar")
                return 'ERRO_CRITICO', "Falha ao preencher o campo 'Descontar da Carta' do Lance Livre."
        else:
            logging.info("[TIPO] TAB ativo indica Lance Fixo. Prosseguindo sem preencher campos.")
        
        log_separator()
        logging.info("[SIMULAÇÃO] Simulando lance...")
        simular_locators = [
            ServopaLanceLocators.SIMULAR_BUTTON,
            (By.XPATH, "//a[@id='btn_simular']"),
            (By.XPATH, "//a[contains(normalize-space(.), 'Simular Lance')]")
        ]
        # Tenta clique robusto em 'Simular'
        if not click_first_available(driver, simular_locators, timeout_each=10):
            save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}-simular")
            raise Exception("Falha ao acionar 'Simular Lance' (nenhum seletor funcionou).")

        # Aguarda recarregamento ou mudanças após simular
        time.sleep(0.5)
        remover_loading(driver)
        try:
            # Espera por algum sinal de mudança de tela: presença de 'Registrar' ou do input de protocolo
            WebDriverWait(driver, 12).until(
                lambda d: find_element(d, *ServopaLanceLocators.REGISTRAR_LINK, timeout=1)
                or find_element(d, *ServopaLanceLocators.REGISTRAR_BUTTON, timeout=1)
                or find_element(d, *ServopaLanceLocators.PROTOCOLO_ANTERIOR_INPUT, timeout=1)
            )        
        except Exception:
            logging.info("Após 'Simular', sinais de mudança não apareceram a tempo; prosseguindo com verificações padrão.")

        logging.info("Verificando se lance já foi realizado anteriormente (protocolo existente)...")
        if find_element(driver, *ServopaLanceLocators.PROTOCOLO_ANTERIOR_INPUT, timeout=3):
            return 'ERRO_BENIGNO', "Lance já realizado (protocolo anterior encontrado)."
        
        log_separator()
        logging.info("[REGISTRO] Registrando lance e aguardando download...")
        # Tenta múltiplos seletores para maior robustez
        registrar_locators = [
            ServopaLanceLocators.REGISTRAR_BUTTON,
            ServopaLanceLocators.REGISTRAR_LINK,
            ServopaLanceLocators.REGISTRAR_ABSOLUTE,
        ]
        # Aguarda um curto período para o botão/ancora ficar habilitado após a simulação
        try:
            WebDriverWait(driver, 8).until(lambda d: any(
                WebDriverWait(d, 1).until(EC.element_to_be_clickable(loc),)
                for loc in registrar_locators
            ))
        except Exception:
            logging.info("Registrar ainda não clicável após simulação; tentaremos mesmo assim com fallbacks.")
        if not click_first_available(driver, registrar_locators, timeout_each=8):
            save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}-registrar")
            raise Exception("Falha ao acionar o comando 'Registrar' (nenhum seletor funcionou).")

        # Prioriza velocidade: tenta detectar PDF rapidamente; se não, checa modal; se não, espera completo
        quick_pdf = aguardar_pdf_aparecer(download_dir, timeout=4)
        if not quick_pdf:
            # Modal de bloqueio de assembleia (erro esperado)
            try:
                WebDriverWait(driver, 3).until(EC.presence_of_element_located(ServopaLanceLocators.MODAL_CONTAINER))
                modal_text_el = find_element(driver, *ServopaLanceLocators.MODAL_TEXT, timeout=2)
                modal_text = (modal_text_el.text if modal_text_el else '').strip()
                logging.info(f"Modal detectado após Registrar. Mensagem: {modal_text}")
                # Fecha o modal
                try:
                    ok_clicked = click_first_available(driver, [
                        ServopaLanceLocators.MODAL_OK_BUTTON,
                        ServopaLanceLocators.MODAL_OK_BUTTON_BY_TEXT
                    ], timeout_each=2)
                    if not ok_clicked:
                        logging.info("Não foi possível clicar no OK do modal via seletores padrão.")
                except Exception:
                    pass
                return 'ERRO_BENIGNO', f"Bloqueio de assembleia / modal após Registrar: {modal_text}"
            except TimeoutException:
                pass

        # Se quick_pdf apareceu ou não houve modal, aguarda a conclusão normal do download
        pdf_filename = aguardar_download_concluir(download_dir)
        nome_cliente = find_element(driver, *ServopaLanceLocators.NOME_CLIENTE_TEXT).text.strip()
        nome_cliente_sanitizado = sanitizar_nome_arquivo(nome_cliente)
        novo_nome = f"LANCE- {nome_cliente_sanitizado} {grupo}.{cota}-{digito}.pdf"
        caminho_destino = os.path.join(LANCES_BASE_DIR, consultor, novo_nome)
        shutil.move(os.path.join(download_dir, pdf_filename), caminho_destino)
        logging.info(f"[SUCESSO] PDF salvo como: {caminho_destino}")
        return 'SUCESSO', "Lance registrado e PDF salvo com sucesso."
    except Exception as e:
        error_message = f"{type(e).__name__}: {e}"
        logging.error(f"[CRÍTICO] Erro inesperado no fluxo da cota {cota_info['original']}: {error_message}", exc_info=True)
        save_debug_artifacts(driver, os.path.join(LANCES_BASE_DIR, consultor, "Erros"), f"ERRO-{cota_info['original'].replace(',','-')}")
        return 'ERRO_CRITICO', error_message

def parse_lances_from_string(cotas_input):
    """Analisa a string de entrada de cotas e a converte em uma lista de dicionários canônicos.

    Retorna: (cotas_validas, linhas_invalidas_texto, linhas_invalidas_indexados)
    onde linhas_invalidas_indexados = [(numero_linha_1_based, texto)]
    """
    cotas = []
    linhas_invalidas = []
    linhas_invalidas_idx = []
    for idx, raw in enumerate(cotas_input.split("\n"), start=1):
        linha = (raw or '').strip()
        if not linha:
            continue
        canonical_cota = extract_canonical_cota(linha)
        if canonical_cota:
            grupo, cota, digito = canonical_cota
            cotas.append({"grupo": grupo, "cota": cota, "digito": digito, "original": linha})
        else:
            linhas_invalidas.append(linha)
            linhas_invalidas_idx.append((idx, linha))
    if linhas_invalidas:
        logging.warning(f"As seguintes linhas foram ignoradas (formato inválido): {linhas_invalidas}")
    return cotas, linhas_invalidas, linhas_invalidas_idx

def _classificar_benigno(mensagem: str) -> str:
    m = (mensagem or '')
    prefix = "Erro na página de lances: "
    if m.startswith(prefix):
        return m[len(prefix):].strip()

    m_lower = m.lower()
    if 'cota não encontrada' in m_lower:
        return 'Cota Não Existe'
    if 'nenhuma cota com status' in m_lower or 'não ativa' in m_lower:
        return 'Cota Não Ativa'
    if 'protocolo anterior' in m_lower:
        return 'Requer Protocolo'
    if 'fidelidade' in m_lower:
        return 'Lance Fidelidade'
    if 'extrato da cota está cancelado' in m_lower:
        return 'Extrato Cancelado'
    if 'bloqueio de assembleia' in m_lower or 'modal após registrar' in m_lower or 'bloqueado' in m_lower:
        return 'Bloqueio em Assembleia'
    
    # Se nenhuma categoria específica corresponder, retorna a própria mensagem como categoria.
    return m if m else 'Benigno'

def _classificar_critico(erro: str) -> str:
    # erro vem no formato "TipoException: msg" quando possível
    if not erro:
        return 'Erro Genérico'
    tipo = erro.split(':', 1)[0].strip()
    # Normaliza alguns nomes
    if 'TimeoutException' in tipo:
        return 'TimeoutException'
    if 'StaleElementReferenceException' in tipo:
        return 'StaleElementReferenceException'
    if 'WebDriverException' in tipo:
        return 'WebDriverException'
    if 'Falha ao acionar' in erro or 'clicar' in erro.lower():
        return 'Erro de Clique'
    return tipo or 'Erro Genérico'

def _escrever_relatorio_erros(consultor: str, linhas_invalidas_idx, buckets_benignos, buckets_criticos, resumo_sucesso, arquivo_saida, pdf_count: int, cotas_puladas: int, sucesso_count: int, nao_processadas_count: int):
    agora = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    # Ordenação das categorias por quantidade desc, depois nome
    def _ordenado(buckets):
        return sorted(((k, sorted(set(v))) for k, v in buckets.items() if v), key=lambda x: (-len(x[1]), x[0]))

    benignos_ord = _ordenado(buckets_benignos)
    criticos_ord = _ordenado(buckets_criticos)
    total_benignos = sum(len(v) for _, v in benignos_ord)
    total_criticos = sum(len(v) for _, v in criticos_ord)
    total_invalidas = len(linhas_invalidas_idx or [])

    sep = "=" * 66
    sub = "-" * 66
    linhas = []
    linhas.append(sep)
    linhas.append(f"RELATÓRIO DE ERROS DA EXECUÇÃO  |  {agora}")
    linhas.append(sep)
    linhas.append(f"Consultor: {consultor}")
    
    # Linha 1: Resumo da Execução
    resumo_execucao = (
        f"Resumo da Execução: {resumo_sucesso} informadas | {cotas_puladas} puladas | "
        f"{sucesso_count} sucesso | {total_benignos} benignos | {total_criticos} críticos | "
        f"{nao_processadas_count} não processadas | {total_invalidas} inválidas"
    )
    linhas.append(resumo_execucao)

    # Linha 2: Status Final da Pasta
    if pdf_count >= 0:
        linhas.append(f"Status Final da Pasta: {pdf_count} PDFs encontrados.")
    
    linhas.append(sub)

    # 1) Críticos (inclui linhas inválidas)
    if total_invalidas or total_criticos:
        if total_invalidas:
            linhas.append("  • Tipo: Linha inválida na entrada de cotas")
            for (n, texto) in linhas_invalidas_idx:
                linhas.append(f"    - Linha {n}: '{texto}'")
        for categoria, cotas in criticos_ord:
            linhas.append(f"  • {categoria}  [{len(cotas)}]")
            for c in cotas:
                linhas.append(f"      - {c}")
        linhas.append(sub)

    # 2) Benignos
    if total_benignos:
        for categoria, cotas in benignos_ord:
            linhas.append(f"  • {categoria}  [{len(cotas)}]")
            for c in cotas:
                linhas.append(f"      - {c}")
        linhas.append(sub)

    # 3) Sem erros
    if not total_invalidas and not total_benignos and not total_criticos:
        linhas.append("Nenhuma ocorrência registrada nesta execução.")

    # Linha em branco para separar execuções
    linhas.append("")
    conteudo = "\n".join(linhas)
    try:
        with open(arquivo_saida, 'a', encoding='utf-8') as f:
            f.write(conteudo)
        logging.info(f"Relatório de erros gravado em: {arquivo_saida}")
    except Exception as e:
        logging.error(f"Falha ao gravar relatório de erros em '{arquivo_saida}': {e}")

def _aguardar_enquanto_pausado(pause_flag, stop_flag):
    """Bloqueia (com polling) enquanto pause_flag estiver setado, permitindo que
    o usuário retome de onde parou. Só é chamado ENTRE cotas (nunca no meio de
    uma cota em andamento) — pausar durante um clique 'Simular'/'Registrar'
    arriscaria deixar o site em estado inconsistente, então a cota atual sempre
    termina antes do pause ter efeito. Sai imediatamente se stop_flag for setado
    enquanto pausado (permite cancelar um job pausado sem precisar retomá-lo)."""
    if pause_flag is None or not pause_flag.is_set():
        return
    logging.info("⏸️  Automação pausada pelo usuário. Aguardando retomada...")
    while pause_flag.is_set():
        if stop_flag.is_set():
            logging.info("Parada solicitada enquanto pausado. Encerrando sem retomar.")
            return
        time.sleep(0.5)
    logging.info("▶️  Automação retomada.")


def executar_verificacao_nomes(consultor):
    """Ponto de entrada para a verificação de nomes de arquivos a partir da GUI."""
    if not consultor:
        logging.error("Nome do consultor não fornecido para verificação.")
        return None
    logging.info(f"Disparando verificação de nomes para o consultor: {consultor}")
    consultor_path = os.path.join(LANCES_BASE_DIR, consultor)
    return verificar_e_corrigir_nomes_pdf(consultor_path)


def main(consultor, cotas_input, stop_flag, download_dir=None, display=None, firefox_profile_path=None, driver_ref=None, pause_flag=None):
      """
      Função principal que orquestra a automação com retentativas de login e relatório.

      download_dir/display/firefox_profile_path são opcionais e existem para permitir que
      múltiplos jobs concorrentes (camada web) rodem isolados: cada um com sua própria pasta
      de download, display X virtual (para visualização ao vivo via VNC) e perfil de Firefox.
      Quando omitidos, o comportamento padrão (uso local/Tkinter) é preservado.

      driver_ref: dict opcional (ex.: {}) onde a instância ativa do WebDriver é
      publicada em driver_ref['driver'] assim que o login é bem-sucedido, e
      removida (None) quando o navegador é encerrado. Permite que a camada web
      capture screenshots ao vivo de outra thread sem acoplar este módulo a
      nenhum framework web.

      pause_flag: threading.Event opcional. Verificado apenas ENTRE cotas (nunca
      no meio de uma cota em andamento — ver _aguardar_enquanto_pausado). Enquanto
      setado, a automação fica ociosa (navegador aberto, sem novas ações) até ser
      limpo ou até stop_flag ser setado.
      """
      download_dir = download_dir or DOWNLOAD_DIR
      summary = {
          "total_cotas": 0, "cotas_puladas": 0, "cotas_a_processar": 0,
          "sucesso": 0, "benigno": 0, "critico": 0
      }
      log_banner(f"INÍCIO DA AUTOMAÇÃO - Consultor: {consultor}")

      # Garante que a pasta do consultor e de downloads existam
      os.makedirs(os.path.join(LANCES_BASE_DIR, consultor), exist_ok=True)
      os.makedirs(download_dir, exist_ok=True)

      cotas, linhas_invalidas, linhas_invalidas_idx = parse_lances_from_string(cotas_input)
      summary['total_cotas'] = len(cotas)
      if not cotas:
          logging.error("Nenhuma cota válida para processar.")
          # Flush aqui se não houver cotas para processar
          flush_log_handlers()
          return summary

      # --- PRÉ-VERIFICAÇÃO DE COTAS ---
      logging.info("--- 🔎 INICIANDO PRÉ-VERIFICAÇÃO DE COTAS EXISTENTES... 🔎 ---" )
      consultor_path = os.path.join(LANCES_BASE_DIR, consultor)
      cotas_a_processar = []
      try:
          existing_pdfs = [f for f in os.listdir(consultor_path) if f.lower().endswith('.pdf') and f.upper().startswith("LANCE")]
          logging.info(f"Encontrados {len(existing_pdfs)} PDFs na pasta do consultor.")
          # Cache para evitar parsing repetido do mesmo nome de arquivo
          filename_cota_cache = {name: parse_cota_from_filename(name) for name in existing_pdfs}
      except FileNotFoundError:
          existing_pdfs = []
          filename_cota_cache = {}
          logging.warning(f"Pasta do consultor '{consultor_path}' não encontrada. Todas as cotas serão processadas como novas.")

      def _digits_only(s):
          return ''.join(ch for ch in str(s) if ch.isdigit())

      def _normalize_tuple(t):
          if not t or len(t) != 3:
              return None
          g, c, d = t
          g = _digits_only(g).zfill(4)[-4:]
          c = _digits_only(c)
          c = c.lstrip('0') or '0'
          d = _digits_only(d)[-1:]  # garante 1 dígito
          return (g, c, d)

      for cota_info in cotas:
          cota_tuple = _normalize_tuple((cota_info['grupo'], cota_info['cota'], cota_info['digito']))
          cota_encontrada = False
          # DEBUG: imprimir mapeamento de arquivos -> tuplas normalizadas uma única vez no início
          # (apenas na primeira cota)
          if cotas.index(cota_info) == 0:
              logging.info("--- DEBUG PRÉ-VERIFICAÇÃO: TUPLAS DE PDFs EXISTENTES ---")
              for pdf_name, pdf_cota_tuple in filename_cota_cache.items():
                  logging.info(f"  {pdf_name} -> { _normalize_tuple(pdf_cota_tuple) }")
              logging.info("--- FIM DEBUG ---")

          logging.info(f"Comparando cota de entrada normalizada: {cota_info['original']} -> {cota_tuple}")
          for pdf_name, pdf_cota_tuple in filename_cota_cache.items():
              pdf_norm = _normalize_tuple(pdf_cota_tuple)
              if pdf_norm and cota_tuple == pdf_norm:
                  logging.info(f"[PULANDO] Cota {cota_info['original']} já existe no arquivo: {pdf_name} (match {_normalize_tuple(pdf_cota_tuple)})")
                  summary['cotas_puladas'] += 1
                  cota_encontrada = True
                  break
          if not cota_encontrada:
              logging.info(f"[OK] Cota {cota_info['original']} é nova e será processada.")
              cotas_a_processar.append(cota_info)

      summary['cotas_a_processar'] = len(cotas_a_processar)
      logging.info(f"--- PRÉ-VERIFICAÇÃO FINALIZADA ---")
      logging.info(f"Resumo: {summary['total_cotas']} recebidas, {summary['cotas_puladas']} já existentes, {len(cotas_a_processar)} a processar.")
      # Flush aqui após o resumo da pré-verificação
      flush_log_handlers()

      if not cotas_a_processar:
          logging.info("Nenhuma nova cota para processar após a pré-verificação.")
          # Este flush é redundante se o de cima funcionar, mas inofensivo.
          flush_log_handlers()
          return summary

      driver = None
      # Buckets de erros para o relatório final
      buckets_benignos = defaultdict(list)
      buckets_criticos = defaultdict(list)
      login_sucesso = False
      max_tentativas_login = 3

      for tentativa in range(1, max_tentativas_login + 1):
          if stop_flag.is_set():
              logging.warning("Parada solicitada pelo usuário antes de iniciar o login.")
              return summary

          try:
              logging.info(f"--- Tentativa de Login #{tentativa}/{max_tentativas_login} ---")
              driver = get_driver(download_dir=download_dir, display=display, firefox_profile_path=firefox_profile_path)
              if driver_ref is not None:
                  driver_ref['driver'] = driver  # publica já antes do login: dá pra ver a tela de login/CAPTCHA
              login(driver)
              login_sucesso = True
              log_banner("LOGIN BEM-SUCEDIDO")
              break  # Sai do loop de tentativas se o login for bem-sucedido
          except InvalidCredentialsException as e:
              logging.warning(f"Credenciais inválidas (tentativa {tentativa}/{max_tentativas_login}). Repetindo login...")
              if driver_ref is not None:
                  driver_ref['driver'] = None
              if driver:
                  try:
                      driver.quit()
                  except Exception:
                      pass
              time.sleep(2)
          except CaptchaDetectedException as e:
              logging.warning(f"{e} - Tentativa {tentativa} falhou. Reiniciando o navegador em 5 segundos...")
              if driver_ref is not None:
                  driver_ref['driver'] = None
              if driver:
                  driver.quit()
              time.sleep(5)
          except Exception as e:
              logging.critical(f"Erro fatal inesperado durante a configuração ou login: {e}", exc_info=True)
              if driver_ref is not None:
                  driver_ref['driver'] = None
              if driver:
                  driver.quit()
              # Interrompe as tentativas em caso de erro grave não relacionado a CAPTCHA
              break

      if not login_sucesso:
          logging.critical("="*60)
          logging.critical("ERRO CRÍTICO: A automação não pôde iniciar após múltiplas tentativas.")
          logging.critical("Um CAPTCHA pode estar bloqueando o acesso ou ocorreu um erro de configuração.")
          logging.critical("Por favor, verifique sua conexão e as configurações no arquivo .env.")
          logging.critical("Se o problema for CAPTCHA, resolva-o manualmente no perfil do Firefox.")
          logging.critical("="*60)
          summary['critico'] = len(cotas_a_processar) # Marca todas como falha se o login falhar
          return summary

      # Lógica de automação principal
      try:
          for cota_info in cotas_a_processar: # Iterar sobre a lista filtrada
              if stop_flag.is_set():
                  logging.info("Parada solicitada pelo usuário. Encerrando o processamento de cotas.")
                  break

              _aguardar_enquanto_pausado(pause_flag, stop_flag)
              if stop_flag.is_set():
                  logging.info("Parada solicitada pelo usuário (durante pausa). Encerrando o processamento de cotas.")
                  break

              status, mensagem = run_automation_for_cota(driver, cota_info, consultor, download_dir=download_dir)
              logging.info(f"Resultado para {cota_info['original']}: {status} - {mensagem}")

              if status == 'SUCESSO':
                  summary['sucesso'] += 1
              elif status == 'ERRO_BENIGNO':
                  summary['benigno'] += 1
                  categoria = _classificar_benigno(mensagem)
                  buckets_benignos[categoria].append(cota_info['original'])
              else:  # ERRO_CRITICO
                  summary['critico'] += 1
                  categoria = _classificar_critico(mensagem)
                  buckets_criticos[categoria].append(cota_info['original'])

              if status != 'SUCESSO':
                  logging.warning(f"Status não foi SUCESSO ({status}). Retornando à página inicial para garantir um estado limpo.")
                  try:
                      click_element(driver, *ServopaLocators.HOME_LOGO_LINK)
                      remover_loading(driver)
                      # Confirma que voltou para um estado conhecido
                      WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.XPATH, "//a[contains(., 'Ferramentas Admin')] ")))
                      logging.info("Retorno à página inicial realizado com sucesso.")
                  except Exception as nav_e:
                      logging.error(f"Falha crítica ao tentar retornar à página inicial: {nav_e}. A automação pode se tornar instável.")

          # Verificação automática final de nomes
          logging.info("--- VERIFICAÇÃO AUTOMÁTICA DE NOMES DE ARQUIVOS ---")
          verificar_e_corrigir_nomes_pdf(consultor_path) # Usar o consultor_path definido anteriormente

      except InvalidSessionIdException as e:
          logging.error(f"Sessão do navegador perdida: {e}. A automação será encerrada.")
          remaining_cotas = len(cotas_a_processar) - (summary['sucesso'] + summary['benigno'] + summary['critico'])
          summary['critico'] += remaining_cotas
      except Exception as e:
          logging.error(f"Erro crítico na execução principal: {e}", exc_info=True)
          remaining_cotas = len(cotas_a_processar) - (summary['sucesso'] + summary['benigno'] + summary['critico'])
          summary['critico'] += remaining_cotas
      finally:
          if driver_ref is not None:
              driver_ref['driver'] = None
          if driver:
              try:
                  driver.quit()
              except InvalidSessionIdException:
                  logging.warning("A sessão do driver já estava inválida ao tentar sair.")
                  pass

          # Contagem de PDFs para o relatório
          final_pdf_count = -1 # Default para indicar erro na contagem
          try:
              consultor_path = os.path.join(LANCES_BASE_DIR, consultor)
              if os.path.exists(consultor_path):
                  final_pdfs = [f for f in os.listdir(consultor_path) if f.lower().endswith('.pdf')]
                  final_pdf_count = len(final_pdfs)
          except Exception as e:
              logging.error(f"Falha ao realizar a contagem final de PDFs para o relatório: {e}")

          # Calcula cotas que não foram processadas em caso de interrupção
          processed_count = summary['sucesso'] + summary['benigno'] + summary['critico']
          unprocessed_count = summary['cotas_a_processar'] - processed_count

          # Banner do resumo final
          log_banner("RESUMO FINAL DA EXECUÇÃO")
          logging.info(f"  ➡️  Cotas Recebidas: {summary.get('total_cotas', 0)}")
          logging.info(f"  ⏭️  Cotas Puladas: {summary.get('cotas_puladas', 0)}")
          logging.info(f"  ⚙️  Cotas a Processar: {summary.get('cotas_a_processar', 0)}")
          log_separator()
          logging.info(f"  ✅ Sucesso: {summary.get('sucesso', 0)}")
          logging.info(f"  ℹ️  Benignos: {summary.get('benigno', 0)}")
          logging.info(f"  ❌ Críticos: {summary.get('critico', 0)}")
          if unprocessed_count > 0:
              logging.warning(f"  ⚠️ Não Processadas (interrompido): {unprocessed_count}")
          # Escreve o relatório final de erros
          try:
              _escrever_relatorio_erros(
                  consultor=consultor,
                  linhas_invalidas_idx=linhas_invalidas_idx,
                  buckets_benignos=buckets_benignos,
                  buckets_criticos=buckets_criticos,
                  resumo_sucesso=summary['total_cotas'],
                  arquivo_saida=ERROS_FILE,
                  pdf_count=final_pdf_count,
                  cotas_puladas=summary['cotas_puladas'],
                  sucesso_count=summary['sucesso'],
                  nao_processadas_count=unprocessed_count,
              )
          except Exception as e:
              logging.error(f"Falha ao gerar o relatório de erros: {e}")
          logging.info(f"Automação finalizada. Retornando resumo: {summary}")

      return summary

if __name__ == "__main__":
    # Exemplo de como testar a função main diretamente
    class MockStopFlag:
        def is_set(self): return False

    main(consultor="Teste", cotas_input="1564,221,1", stop_flag=MockStopFlag())