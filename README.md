# 🏛️ TRF5 Scraper — Scrapy

Scraper desenvolvido em **Python + Scrapy** para coletar informações públicas de processos no site do **Tribunal Regional Federal da 5ª Região (TRF5)**.

Ele permite consultar:

- ✔️ Processos por **CNPJ**
- ✔️ Processos por **Número**
- ✔️ Extração dos detalhes do processo
- ✔️ Extração das movimentações
- ✔️ Salvamento automático em **JSON Lines** (`.jl`)
- ✔️ Salvamento de HTMLs brutos para depuração

---

## 🚀 Como rodar

### 1. Criar ambiente virtual
```bash
python -m venv .venv
```

### 2. Ativar

**Windows**
```bash
.venv\Scripts\activate
```

**Linux/macOS**
```bash
source .venv/bin/activate
```

### 3. Instalar dependências
```bash
pip install -r requirements.txt
```

---

## ▶️ Executando o scraper

### Buscar por CNPJ
```bash
scrapy crawl trf5 -a cnpj="00.000.000/0001-91"
```

### Buscar por número do processo
```bash
scrapy crawl trf5 -a numero="0015648-78.1999.4.05.0000"
```

### Rodar com logs detalhados
```bash
scrapy crawl trf5 -a cnpj="00.000.000/0001-91" -s LOG_LEVEL=DEBUG
```

---

## 📂 Onde os dados são salvos?

Os itens extraídos são gravados automaticamente em:

```
data/trf5_processos.jl
```

Além disso, os HTMLs brutos são salvos para depuração em:

```
data/html/
```

