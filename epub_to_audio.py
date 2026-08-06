import os
import sys
import logging
import argparse
import asyncio
import subprocess
from pathlib import Path

import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup
import edge_tts

# Setup de Logging Nativo
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

def clean_html(html_content):
    """
    Extrai texto limpo de conteúdo HTML presente no EPUB.
    Remove tags de script, style e formata os parágrafos para leitura.
    """
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Remove elementos que não contêm texto narrativo
    for element in soup(["script", "style", "head", "title", "meta", "[document]"]):
        element.extract()
        
    text = soup.get_text(separator='\n')
    
    # Limpa linhas vazias múltiplas e espaços extras (strip agressivo)
    lines = (line.strip() for line in text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    text = '\n'.join(chunk for chunk in chunks if chunk)
    
    return text

def extract_chapters(epub_path):
    """
    Carrega o EPUB e extrai todos os itens de documento (capítulos).
    """
    try:
        book = epub.read_epub(epub_path)
    except Exception as e:
        logger.error(f"Erro ao ler o EPUB '{epub_path}': {e}")
        sys.exit(1)

    chapters = []
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_DOCUMENT:
            chapters.append(item.get_content())
            
    return chapters

def chunk_text(text, max_len=4000):
    """
    Divide o texto em pedaços menores (chunks) preservando parágrafos,
    para evitar timeout ou sobrecarga no limite de caracteres do TTS.
    """
    paragraphs = text.split('\n')
    chunks = []
    current_chunk = ""
    
    for p in paragraphs:
        if len(current_chunk) + len(p) < max_len:
            current_chunk += p + "\n"
        else:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            current_chunk = p + "\n"
            
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
        
    return chunks

async def generate_audio_for_chunk(text, output_file, voice):
    """
    Gera o áudio utilizando a rede neural do edge-tts.
    """
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_file)

async def process_chapters(chapters, output_dir, voice):
    """
    Processa todos os capítulos de forma stateful (Tolerância a falhas).
    Divide cada capítulo em chunks menores, se necessário, e salva o progresso.
    """
    os.makedirs(output_dir, exist_ok=True)
    audio_files = []
    
    for chapter_idx, html_content in enumerate(chapters):
        chapter_num = chapter_idx + 1
        text = clean_html(html_content)
        
        # Ignorar capítulos vazios (como páginas em branco ou apenas metadados)
        if not text.strip():
            logger.debug(f"Capítulo {chapter_num} vazio após limpeza. Pulando...")
            continue
            
        chunks = chunk_text(text, max_len=4000)
        
        for chunk_idx, chunk_text_content in enumerate(chunks):
            part_num = chunk_idx + 1
            
            # Formato: chapter_0001_part_0001.mp3
            output_file = os.path.join(output_dir, f"chapter_{chapter_num:04d}_part_{part_num:04d}.mp3")
            audio_files.append(output_file)
            
            # Verificação Stateful: se o arquivo já existe e tem tamanho maior que zero, pule
            if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                logger.info(f"Capítulo {chapter_num}, Parte {part_num}/{len(chunks)} já processado. Retomando...")
                continue
                
            logger.info(f"Processando Capítulo {chapter_num}/{len(chapters)} - Parte {part_num}/{len(chunks)}...")
            
            try:
                await generate_audio_for_chunk(chunk_text_content, output_file, voice)
            except Exception as e:
                logger.error(f"Falha na geração de áudio (Cap: {chapter_num}, Parte: {part_num}): {e}")
                sys.exit(1)
            
    return audio_files

def concatenate_audio_files(audio_files, final_output):
    """
    Utiliza subprocess para chamar o ffmpeg e concatenar todos os arquivos MP3.
    """
    logger.info("Iniciando a montagem final do Audiobook com ffmpeg...")
    
    # Cria um list file único baseado no arquivo de saída
    list_file = f"concat_list_{os.path.basename(final_output)}.txt"
    try:
        with open(list_file, 'w', encoding='utf-8') as f:
            for audio in audio_files:
                if os.path.exists(audio) and os.path.getsize(audio) > 0:
                    # Resolve caminho absoluto e formata para o padrão ffmpeg concat
                    safe_path = os.path.abspath(audio).replace("'", "'\\''")
                    f.write(f"file '{safe_path}'\n")
                    
        cmd = [
            'ffmpeg', '-y', 
            '-f', 'concat', 
            '-safe', '0', 
            '-i', list_file, 
            '-c', 'copy', 
            final_output
        ]
        
        logger.info(f"Executando ffmpeg: {' '.join(cmd)}")
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        
        if result.returncode != 0:
            logger.error(f"Erro na concatenação do ffmpeg:\n{result.stderr}")
            sys.exit(1)
            
        logger.info(f"Audiobook gerado com SUCESSO: {final_output}")
        
    finally:
        if os.path.exists(list_file):
            os.remove(list_file)

async def process_single_epub(epub_path, voice, output_file, workdir):
    logger.info(f"=== Iniciando Processamento: {epub_path} ===")
    
    epub_filename = os.path.basename(epub_path)
    book_name = os.path.splitext(epub_filename)[0]
    
    if not workdir:
        workdir = os.path.join("output", f"{book_name}_tmp_audio")
        
    if not output_file:
        output_file = os.path.join("output", f"{book_name}.mp3")

    logger.info(f"Voz: {voice}")
    logger.info(f"Diretório Stateful: {workdir}")
    logger.info(f"Saída Final: {output_file}")
    
    # 1. Parseamento Inteligente
    logger.info("Lendo a estrutura do arquivo EPUB...")
    chapters = extract_chapters(epub_path)
    logger.info(f"Total de fragmentos (capítulos/páginas) detectados: {len(chapters)}")
    
    # 2. Chunking e Geração Resiliente
    audio_files = await process_chapters(chapters, workdir, voice)
    
    if not audio_files:
        logger.error(f"Nenhum arquivo de áudio foi gerado para {epub_path}.")
        return
        
    # 3. Montagem Final (FFmpeg)
    concatenate_audio_files(audio_files, output_file)
    
    logger.info(f"Conversão concluída para '{book_name}'. Arquivos temporários em '{workdir}'.")
    logger.info("================================================")

async def main():
    parser = argparse.ArgumentParser(
        description="Conversor de EPUB para Audiobook (MP3) resiliente, desenvolvido com Edge-TTS."
    )
    parser.add_argument('epub_path', nargs='?', default=None, help="Caminho para o arquivo EPUB. Se não especificado, processará todos os EPUBs na pasta 'input/'.")
    parser.add_argument('-o', '--output', default=None, help="Arquivo de saída. Se não especificado, será salvo na pasta 'output/'.")
    parser.add_argument('-v', '--voice', default="pt-BR-AntonioNeural", help="Voz neural a utilizar (padrão: pt-BR-AntonioNeural).")
    parser.add_argument('-w', '--workdir', default=None, help="Diretório de estado/temporário para as partes do áudio.")
    
    args = parser.parse_args()
    
    # Cria as pastas padrão se não existirem
    os.makedirs("input", exist_ok=True)
    os.makedirs("output", exist_ok=True)
    
    if args.epub_path:
        if not os.path.exists(args.epub_path):
            logger.error(f"Arquivo EPUB não encontrado: {args.epub_path}")
            sys.exit(1)
        await process_single_epub(args.epub_path, args.voice, args.output, args.workdir)
    else:
        logger.info("Modo em lote (Batch Mode) ativado. Buscando arquivos na pasta 'input/'...")
        epubs = list(Path("input").glob("*.epub"))
        if not epubs:
            logger.error("Nenhum arquivo EPUB encontrado na pasta 'input/'.")
            logger.info("Coloque seus arquivos .epub na pasta 'input/' ou especifique o caminho do arquivo via linha de comando.")
            sys.exit(1)
            
        for epub_file in epubs:
            await process_single_epub(str(epub_file), args.voice, None, None)


if __name__ == "__main__":
    # Ajuste de loop de evento assíncrono, útil dependendo do ambiente
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("\nProcesso interrompido pelo usuário (SIGINT).")
        logger.info("Os dados processados até o momento foram salvos. Execute novamente para retomar de onde parou.")
        sys.exit(1)
