def _sanitize_nome(nome: str) -> str:
    if not nome:
        return nome
    n = str(nome)
    # Remove qualquer sufixo de "ASSEMBLEIA/ASSEMBLÉIA N 1234.56-7" e o que vier após
    n = re.split(r"\bASSEMBL[EÉ]IA\b", n, flags=re.IGNORECASE)[0]
    # Remove TODOS os padrões de grupo/cota/dígito que apareçam (pode haver múltiplos)
    # Padrão: 4 dígitos + separador + números/vírgulas + hífen + 1 dígito
    while True:
        antes = n
        n = re.sub(r"\s*\d{4}[.,\s]?[\d,]+[-\s]?\d\s*$", "", n)
        if n == antes:  # Nada mais para remover
            break
    # Espaços múltiplos
    n = re.sub(r"\s+", " ", n).strip()
    return n
import re
import os
import shutil
import logging
from pypdf import PdfReader

# Configuração básica de logging para este módulo
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def extract_canonical_cota(text):
    """
    Extrai um conjunto canônico (grupo, cota, digito) de uma string de texto.
    """
    if not text:
        return None
    
    parts = re.findall(r'\d+', str(text))

    # Suporta dois formatos:
    # A) Três grupos: grupo(4) sep cota(1..4) sep digito(1)
    # B) Dois grupos: primeiro com (4 + >=1) dígitos -> split em grupo(4)+cota(resto), segundo é digito(1)
    if len(parts) == 3:
        grupo, cota, digito = parts
        if len(grupo) == 4 and 1 <= len(cota) <= 4 and len(digito) == 1:
            return (grupo, cota, digito)
        return None
    elif len(parts) == 2:
        inteiro, digito = parts
        if len(digito) == 1 and len(inteiro) >= 5:
            grupo = inteiro[:4]
            cota = inteiro[4:]
            if 1 <= len(cota) <= 4:
                return (grupo, cota, digito)
        return None
    else:
        return None

def parse_cota_from_filename(filename):
    """Extrai (grupo, cota, digito) de um nome de arquivo formatado.

    Suporta nomes como: "LANCE- {NOME} 1532.69-5.pdf" (texto livre entre LANCE e os números)
    """
    match = re.search(r'LANCE[- ]?.*?(\d{4})[.,\s]?([\d,]+)[-\s]?(\d)\.pdf', filename, re.IGNORECASE)
    if match:
        grupo = match.group(1)
        cota = match.group(2)
        digito = match.group(3)
        return (grupo, cota, digito)
    return None

def _extrair_info_pdf(caminho_pdf):
    """Função interna para extrair nome, grupo, cota e digito de um PDF, com logging objetivo."""
    try:
        filename_only = os.path.basename(caminho_pdf)
        logging.info(f"---- Analisando PDF: {filename_only} ----")
        
        reader = PdfReader(caminho_pdf)
        if not reader.pages:
            logging.warning(f"PDF '{filename_only}' corrompido ou sem páginas.")
            return None, None, None, None, "PDF corrompido ou sem páginas"
        
        texto = "".join(page.extract_text() or "" for page in reader.pages)
        texto_limpo = re.sub(r'\s+', ' ', texto).strip()
        nome = None
        # 1) Tentar múltiplos rótulos comuns para o nome
        # Padrão mais amplo para capturar nomes com &, números, acentos, etc
        padroes_nome = [
            r"Consorciado\s*[:\-]?\s*([A-Za-zÀ-ÿ0-9&.,'\-\s()]+?)(?=\s+(?:Grupo|Cota|Extrato|Dados|CPF|CNPJ|\d{4}[.,]))",
            r"Cliente\s*[:\-]?\s*([A-Za-zÀ-ÿ0-9&.,'\-\s()]+?)(?=\s+(?:Grupo|Cota|Extrato|Dados|CPF|CNPJ|\d{4}[.,]))",
            r"Nome\s*[:\-]?\s*([A-Za-zÀ-ÿ0-9&.,'\-\s()]+?)(?=\s+(?:Grupo|Cota|Extrato|Dados|CPF|CNPJ|\d{4}[.,]))",
            # Fallback sem lookahead (pode pegar mais que o necessário, mas sanitizamos depois)
            r"Consorciado\s*[:\-]?\s*([A-Za-zÀ-ÿ0-9&.,'\-\s()]{5,})",
            r"Cliente\s*[:\-]?\s*([A-Za-zÀ-ÿ0-9&.,'\-\s()]{5,})",
        ]
        for pat in padroes_nome:
            m = re.search(pat, texto_limpo, re.IGNORECASE)
            if m:
                nome = (m.group(1) or '').strip().upper()
                # Corta em palavras-chave comuns (caso o lookahead não tenha funcionado)
                nome = re.split(r"\b(Grupo|Cota|Extrato|Dados|CPF|CNPJ)\b", nome, flags=re.IGNORECASE)[0].strip()
                # Remove números de grupo/cota que possam ter sido capturados
                nome = re.sub(r"\s*\d{4}[.,\s]?[\d,]+[-\s]?\d.*$", "", nome).strip()
                if nome and len(nome) >= 3:  # Nome válido
                    break
                nome = None  # Descarta se muito curto

        grupo_extracted = None
        cota_extracted = None
        digito_extracted = None

        # Regex para o padrão da cota: 4 dígitos (grupo) [separador] [dígitos/vírgulas] (cota) - [1 dígito] (dígito)
        cota_pattern_in_text = r"(\d{4})[.,\s]?([\d,]+)[-\s]?(\d)"
        
        # Priorizar busca da cota após o nome do consorciado
        if nome:
            escaped_nome = re.escape(nome)
            match = re.search(rf"{escaped_nome}\s*{cota_pattern_in_text}", texto_limpo, re.IGNORECASE)
            if match:
                grupo_extracted = match.group(1)
                cota_extracted = match.group(2)
                digito_extracted = match.group(3)
        
        # Se não encontrou após o nome, tentar após o label "Cota"
        if not grupo_extracted:
            match = re.search(rf"Cota\s*{cota_pattern_in_text}", texto_limpo, re.IGNORECASE)
            if match:
                grupo_extracted = match.group(1)
                cota_extracted = match.group(2)
                digito_extracted = match.group(3)

        # Se ainda não encontrou, tentar uma busca geral pelo padrão da cota no texto
        if not grupo_extracted:
            match = re.search(cota_pattern_in_text, texto_limpo)
            if match:
                grupo_extracted = match.group(1)
                cota_extracted = match.group(2)
                digito_extracted = match.group(3)

        # Fallback se não encontrar o nome por palavra-chave: tentar extrair do início do texto
        # até encontrar o padrão de grupo e cota
        if not nome:
            m_inicio = re.search(rf"^([A-Za-zÀ-ÿ0-9&.,'\-\s()]+?)\s+{cota_pattern_in_text}", texto_limpo)
            if m_inicio:
                candidate = m_inicio.group(1).strip().upper()
                # Ignorar se o candidato contiver palavras-chave que indicam cabeçalho/documento
                palavras_ignorar = ["COMPROVANTE", "REGISTRO", "LANCE", "EXTRATO", "CONSORCIO", "SERVOPA"]
                if not any(w in candidate for w in palavras_ignorar):
                    nome = candidate

        # Fallback para grupo/cota/dígito se não encontrado no texto: tentar extrair do nome do arquivo
        if not (grupo_extracted and cota_extracted and digito_extracted):
            cota_file = parse_cota_from_filename(filename_only)
            if cota_file:
                grupo_extracted, cota_extracted, digito_extracted = cota_file
                logging.info(f"  -> Grupo/Cota/Dígito extraídos do nome do arquivo (fallback): {grupo_extracted}.{cota_extracted}-{digito_extracted}")

        # 2) Se nome não encontrado no texto, tentar extrair do NOME DO ARQUIVO (antes do grupo)
        if not nome:
            mfile = re.search(r"LANCE[- ]?(.*?)\s+\d{4}[.,\s]?[\d,]+[-\s]?\d\.pdf", filename_only, re.IGNORECASE)
            if mfile:
                nome = (mfile.group(1) or '').strip().upper()
        nome = _sanitize_nome(nome) if nome else nome

        if grupo_extracted and cota_extracted and digito_extracted:
            # Limpa qualquer caractere não numérico (como vírgulas de formatação de milhar)
            grupo_clean = "".join(c for c in grupo_extracted if c.isdigit())
            cota_clean = "".join(c for c in cota_extracted if c.isdigit())
            digito_clean = "".join(c for c in digito_extracted if c.isdigit())
            
            if nome:
                logging.info(f"  ✓ PDF lido: Nome='{nome}' | Grupo={grupo_clean} | Cota={cota_clean} | Dígito={digito_clean}")
            else:
                logging.warning(f"  ⚠ Nome NÃO encontrado no PDF | Grupo={grupo_clean} | Cota={cota_clean} | Dígito={digito_clean}")
            return nome, grupo_clean, cota_clean, digito_clean, None
        else:
            erro_msg = f"  ✗ Falha na extração: Nome={'OK' if nome else 'FALTA'} | Grupo={'OK' if grupo_extracted else 'FALTA'} | Cota={'OK' if cota_extracted else 'FALTA'} | Dígito={'OK' if digito_extracted else 'FALTA'}"
            logging.error(erro_msg)
            return None, None, None, None, erro_msg

    except Exception as e:
        logging.error(f"Erro crítico ao ler PDF '{os.path.basename(caminho_pdf)}': {e}", exc_info=True)
        return None, None, None, None, f"Erro crítico de leitura do PDF: {e}"

def verificar_e_corrigir_nomes_pdf(consultor_path):
    """Verifica e corrige os nomes dos arquivos PDF em uma pasta, usando uma estratégia de quarentena para conflitos."""
    logging.info(f"--- Iniciando verificação de nomes em: {consultor_path} ---")
    report = {
        'total_scanned': 0, 'renamed': 0, 'correct': 0, 
        'conflicts': 0, 'errors': 0
    }
    if not os.path.exists(consultor_path):
        logging.warning(f"Pasta do consultor '{consultor_path}' não existe.")
        return report

    conflitos_path = os.path.join(consultor_path, "Conflitos")
    arquivos_para_renomear = []

    # 1ª Passada: Identificar arquivos a serem renomeados
    pdf_files = [f for f in os.listdir(consultor_path) if f.lower().endswith('.pdf') and f.upper().startswith("LANCE")]
    report['total_scanned'] = len(pdf_files)

    for filename in pdf_files:
        caminho_completo = os.path.join(consultor_path, filename)
        # SEMPRE extrair informações do CONTEÚDO do PDF (fonte da verdade)
        nome_pdf, grupo_pdf, cota_pdf, digito_pdf, erro = _extrair_info_pdf(caminho_completo)

        if erro:
            logging.warning(f"Erro ao ler '{filename}': {erro}")
            report['errors'] += 1
            continue

        # Validar que temos todas as informações necessárias do PDF
        if not grupo_pdf or not cota_pdf or not digito_pdf:
            logging.error(f"Dados incompletos no PDF '{filename}': Grupo={grupo_pdf}, Cota={cota_pdf}, Dígito={digito_pdf}")
            report['errors'] += 1
            continue

        # ESTRATÉGIA ASSERTIVA: Usar APENAS o conteúdo do PDF
        # 1. Se o PDF tem nome, usar ele
        # 2. Se não, tentar extrair do nome do arquivo (mas sanitizar TUDO)
        if nome_pdf:
            base_nome = nome_pdf
            logging.info(f"  -> Nome do conteúdo do PDF: '{base_nome}'")
        else:
            # Fallback: extrair do nome do arquivo, mas remover TODOS os números
            nome_arquivo_match = re.search(r"LANCE[- ]?(.*?)\s+\d{4}", filename, re.IGNORECASE)
            if nome_arquivo_match:
                base_nome = nome_arquivo_match.group(1).strip().upper()
                logging.info(f"  -> Nome extraído do arquivo (fallback): '{base_nome}'")
            else:
                logging.error(f"Não foi possível extrair nome para '{filename}'")
                report['errors'] += 1
                continue
        
        # Sanitizar o nome (remover ASSEMBLEIA, números extras, etc)
        base_nome = _sanitize_nome(base_nome)
        logging.info(f"  -> Nome após sanitização: '{base_nome}'")
        
        # Validar que o nome não ficou vazio
        if not base_nome or len(base_nome) < 3:
            logging.error(f"Nome inválido após sanitização para '{filename}': '{base_nome}'")
            report['errors'] += 1
            continue
        
        # Montar o nome CORRETO baseado no conteúdo do PDF
        nome_sanitizado = re.sub(r'[\/:*?"<>|]', '_', base_nome)
        novo_nome = f"LANCE- {nome_sanitizado} {grupo_pdf}.{cota_pdf}-{digito_pdf}.pdf"
        
        # Log detalhado para debug
        logging.info(f"  -> Arquivo atual: '{filename}'")
        logging.info(f"  -> Conteúdo PDF: Grupo={grupo_pdf}, Cota={cota_pdf}, Dígito={digito_pdf}")
        logging.info(f"  -> Novo nome (baseado no PDF): '{novo_nome}'")

        if filename == novo_nome:
            logging.info(f"  -> ✓ Nome correto")
            report['correct'] += 1
        else:
            logging.info(f"  -> ✗ Precisa renomear")
            arquivos_para_renomear.append((caminho_completo, novo_nome))

    if not arquivos_para_renomear:
        logging.info("Nenhum arquivo precisa ser renomeado.")
        return report

    # --- DEBUG LOGS --- (Adicionado para depuração)
    logging.info("--- DEBUG: Detalhes dos arquivos para renomear ---")
    for caminho_antigo, novo_nome_debug in arquivos_para_renomear:
        filename_debug = os.path.basename(caminho_antigo)
        logging.info(f"DEBUG: Original: '{filename_debug}' (bytes={filename_debug.encode('utf-8')})")
        logging.info(f"DEBUG: Novo Nome: '{novo_nome_debug}' (bytes={novo_nome_debug.encode('utf-8')})")
        logging.info(f"DEBUG: Comparação: {filename_debug == novo_nome_debug}")
    logging.info("--- FIM DEBUG ---")

    # 2ª Passada: Renomear com tratamento de conflitos
    for caminho_antigo, novo_nome in arquivos_para_renomear:
        caminho_novo = os.path.join(consultor_path, novo_nome)
        try:
            if os.path.exists(caminho_novo):
                logging.warning(f"CONFLITO: O destino '{novo_nome}' já existe. Movendo original para a pasta de quarentena.")
                if not os.path.exists(conflitos_path):
                    os.makedirs(conflitos_path)
                shutil.move(caminho_antigo, os.path.join(conflitos_path, os.path.basename(caminho_antigo)))
                report['conflicts'] += 1
            else:
                os.rename(caminho_antigo, caminho_novo)
                logging.info(f"CORRIGIDO: '{os.path.basename(caminho_antigo)}' -> '{novo_nome}'")
                report['renamed'] += 1
        except Exception as e:
            logging.error(f"FALHA AO RENOMEAR '{os.path.basename(caminho_antigo)}': {e}")
            report['errors'] += 1

    # 3ª Passada: Tentar resolver quarentena
    if os.path.exists(conflitos_path):
        logging.info("--- Tentando resolver arquivos em quarentena ---")
        for filename in os.listdir(conflitos_path):
            caminho_quarentena = os.path.join(conflitos_path, filename)
            nome_pdf, grupo_pdf, cota_pdf, digito_pdf, erro = _extrair_info_pdf(caminho_quarentena)
            
            if erro:
                logging.warning(f"Erro ao processar quarentena '{filename}': {erro}")
                continue
                
            # Preferir nome do arquivo original
            nome_arquivo_match = re.search(r"LANCE[- ]?(.*?)\s+\d{4}[.,\s]?[\d,]+[-\s]?\d\.pdf", filename, re.IGNORECASE)
            if nome_arquivo_match:
                base_nome = nome_arquivo_match.group(1).strip().upper()
            else:
                base_nome = nome_pdf or ""
            base_nome = _sanitize_nome(base_nome)
            nome_sanitizado = re.sub(r'[\/:*?"<>|]', '_', base_nome)
            novo_nome_final = f"LANCE- {nome_sanitizado} {grupo_pdf}.{cota_pdf}-{digito_pdf}.pdf"
            caminho_final = os.path.join(consultor_path, novo_nome_final)
            
            if not os.path.exists(caminho_final):
                shutil.move(caminho_quarentena, caminho_final)
                logging.info(f"RESOLVIDO: '{filename}' movido para '{novo_nome_final}'")
                report['conflicts'] -= 1 # Conflito resolvido
                report['renamed'] += 1
            else:
                logging.error(f"NÃO RESOLVIDO: Conflito para '{filename}' persiste. O arquivo permanece em quarentena.")
        
        if not os.listdir(conflitos_path):
            os.rmdir(conflitos_path)
            logging.info("Pasta de conflitos resolvida e removida.")

    logging.info("--- Verificação de nomes finalizada ---")
    return report


