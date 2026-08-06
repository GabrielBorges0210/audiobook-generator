# EPUB to Audiobook Converter

Esse projeto foi totalmente vibe-codado e estou disponibilizando caso alguém tenha a mesma necessidade e queira usar.
Um conversor automatizado que transforma livros digitais (`.epub`) em Audiobooks (`.mp3`), utilizando a tecnologia neural de conversão de texto em fala (TTS) da Microsoft (Edge-TTS).

## Recursos

- **Vozes Neurais**: Utiliza o Microsoft Edge TTS para a narração.
- **Tolerância a Falhas**: Salva o progresso de cada capítulo. Se o processo for interrompido, ele recomeça de onde parou.
- **Processamento em Lote (Batch)**: Processa automaticamente todos os livros adicionados na pasta `input/`.
- **Limpeza de Texto**: Remove tags HTML, scripts e formatações estruturais indesejadas do EPUB.

## Estrutura do Projeto

A estrutura de diretórios do projeto é a seguinte:

```text
.
├── input/                  # Coloque os arquivos .epub neste diretório
├── output/                 # Os arquivos .mp3 gerados serão salvos aqui
├── epub_to_audio.py        # O script principal
├── requirements.txt        # Dependências do Python
└── README.md               # Esta documentação
```

## Pré-requisitos

1. **Python 3.7+**
2. **FFmpeg** (Necessário para a concatenação final do áudio)
   - **Linux (Ubuntu/Debian)**: `sudo apt install ffmpeg`
   - **Linux (Fedora/RHEL)**: `sudo dnf install ffmpeg`
   - **macOS**: `brew install ffmpeg`
   - **Windows**: Baixe e instale o FFmpeg ou instale via winget: `winget install ffmpeg`

## Instalação

1. Clone o repositório ou baixe os arquivos.
2. Crie um ambiente virtual:
   ```bash
   python -m venv venv
   source venv/bin/activate  # No Windows: venv\Scripts\activate
   ```
3. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```

## Como Usar

### Opção 1: Processamento em Lote

1. Coloque os arquivos `.epub` na pasta `input/`.
2. Execute o script sem argumentos:
   ```bash
   python epub_to_audio.py
   ```
3. O script converterá os arquivos e salvará os resultados na pasta `output/`.

### Opção 2: Especificando um Arquivo

Para converter um arquivo específico e definir o local de saída:

```bash
python epub_to_audio.py caminho/para/livro.epub -o meu_audiobook.mp3
```

### Alterando a Voz

A voz padrão é `pt-BR-AntonioNeural`. Para utilizar outra voz, use o parâmetro `-v`:

```bash
python epub_to_audio.py -v pt-BR-FranciscaNeural
```

*Para listar as vozes disponíveis, execute o comando `edge-tts --list-voices` no terminal.*

### Como Remover Capítulos Indesejados (Geração Manual)

Caso o EPUB contenha capítulos que não devem constar no áudio final (como sumário ou introdução), é possível realizar a montagem manual:

1. Execute o script e aguarde a geração dos arquivos temporários, ou interrompa-o após processar a parte desejada.
2. Acesse a pasta temporária gerada (ex: `output/NomeDoLivro_tmp_audio/`) e exclua os arquivos `.mp3` correspondentes aos capítulos que deseja remover.
3. Para juntar os arquivos restantes, crie uma lista e utilize o FFmpeg. No terminal, dentro da pasta temporária, execute:

   ```bash
   # 1. Gera um arquivo txt com a lista dos arquivos mp3 presentes na pasta
   for f in *.mp3; do echo "file '$PWD/$f'" >> juntar.txt; done
   
   # 2. Concatena os arquivos em um único arquivo de áudio na pasta superior
   ffmpeg -f concat -safe 0 -i juntar.txt -c copy ../Meu_Audiobook_Final.mp3
   ```

*(Nota: Se o script for interrompido, um arquivo `concat_list.txt` pode ser gerado na raiz. Ele também pode ser editado manualmente para remover as linhas indesejadas e utilizado no FFmpeg).*

## Como Funciona

1. **Extração**: O texto do EPUB é extraído usando `ebooklib` e `BeautifulSoup`.
2. **Divisão**: O texto é dividido em partes menores para respeitar os limites do serviço de TTS.
3. **Geração (Edge-TTS)**: Cada bloco de texto é convertido em um arquivo `.mp3` temporário no diretório `output/<nome_do_livro>_tmp_audio/`.
4. **Montagem (FFmpeg)**: O FFmpeg concatena os arquivos temporários no arquivo de áudio final.
