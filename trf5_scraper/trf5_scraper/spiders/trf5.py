import scrapy

from trf5_scraper.items import ProcessoItem, Envolvido, Movimentacao
from ..utils import parse_br_datetime
import re

class TRF5ProcessosSpider(scrapy.Spider):
    name = "trf5"
    allowed_domains = ["www5.trf5.jus.br", "trf5.jus.br"]
    start_urls = ["http://www5.trf5.jus.br/cp/"]

    custom_settings = {
        "DOWNLOAD_DELAY": 0.5,
    }

    def __init__(self, numeros=None, cnpj=None, *args, **kwargs):
        """
        - numeros: string separada por vírgula com números completos (ex: 0015648-78.1999.4.05.0000,...)
        - cnpj: CNPJ para descoberta (ex: 00.000.000/0001-91)
        """
        super().__init__(*args, **kwargs)
        self.numeros = []
        if numeros:
            self.numeros = [n.strip() for n in numeros.split(",") if n.strip()]
        self.cnpj = cnpj

    def parse(self, response):
        # encontra o form que posta para cp.do
        form = None
        for f in response.css("form"):
            action = (f.attrib.get("action") or "").lower()
            if "cp.do" in action:
                form = f
                break
        if not form:
            self.logger.error("Não encontrei o formulário que posta para cp.do.")
            return

        # XPath do form (pra usar dentro dos helpers)
        form_xpath = form.root.getroottree().getpath(form.root)

        # ================== HELPERS LOCAIS ==================

        def build_formdata_numero(resp, form_xpath_local, numero):
            sel = resp.xpath(form_xpath_local)

            # campo texto (ex: 'filtro')
            num_field = sel.css('input[name="filtro"]::attr(name)').get()
            if not num_field:
                num_field = sel.xpath(
                    ".//*[contains(., 'Nº do processo')]/following::input[@type='text'][1]/@name"
                ).get()
            if not num_field:
                num_field = sel.css('input[type="text"]::attr(name)').get()

            # radio cujo label contenha "processo"
            radio_name = None
            radio_value = None
            for r in sel.css('input[type="radio"]'):
                r_id = r.attrib.get("id")
                label_txt = ""
                if r_id:
                    label_txt = sel.xpath(f'.//label[@for="{r_id}"]//text()').get() or ""
                else:
                    label_txt = r.xpath('following-sibling::text()[1]').get() or ""
                if "processo" in (label_txt or "").lower():
                    radio_name = r.attrib.get("name")
                    radio_value = r.attrib.get("value")
                    break
            if not radio_name or not radio_value:
                first_radio = sel.css('input[type="radio"]')
                if first_radio:
                    radio_name = first_radio.attrib.get("name")
                    radio_value = first_radio.attrib.get("value")

            formdata = {}
            if num_field:
                formdata[num_field] = numero
            if radio_name and radio_value:
                formdata[radio_name] = radio_value

            return formdata

        def build_formdata_cnpj(resp, form_xpath_local, cnpj_value):
            """
            Replica o que o JS 'submitConsulta' faz para CPF/CNPJ:
            - normaliza para apenas dígitos
            - joga no hidden 'filtroCpfRequest'
            - joga também no campo visível 'filtroCPF2'
            - marca o radio 'tipo_xmlcpf'
            - mantém a ordenação já marcada
            """
            sel = resp.xpath(form_xpath_local)

            # normaliza CNPJ: só dígitos
            cnpj_digits = re.sub(r"\D", "", cnpj_value or "")
            if not cnpj_digits:
                self.logger.error("CNPJ vazio ou inválido para montar formdata.")
                return {}

            formdata = {}

            # hidden que o backend realmente lê (mesmo id e name)
            filtro_hidden_name = sel.css('input#filtroCpfRequest::attr(name)').get() \
                or sel.css('input[name="filtroCpfRequest"]::attr(name)').get()
            if filtro_hidden_name:
                formdata[filtro_hidden_name] = cnpj_digits
            else:
                self.logger.error("Não encontrei o campo hidden 'filtroCpfRequest' no form.")
                return {}

            # campo visível de CPF/CNPJ (filtroCPF2) também recebe só dígitos
            filtro_visivel_name = sel.css('input#filtroCPF2::attr(name)').get() \
                or sel.css('input[name="filtroCPF2"]::attr(name)').get()
            if filtro_visivel_name:
                formdata[filtro_visivel_name] = cnpj_digits
            else:
                # se por algum motivo não achar, não mato a requisição,
                # porque o hidden já está preenchido
                self.logger.warning("Não encontrei campo visível 'filtroCPF2'; seguindo só com 'filtroCpfRequest'.")

            # radio de CPF/CNPJ: id=tipo_xmlcpf, name="tipo", value="xmlcpf"
            radio_name = sel.css('input#tipo_xmlcpf::attr(name)').get()
            radio_value = sel.css('input#tipo_xmlcpf::attr(value)').get()
            if radio_name and radio_value:
                formdata[radio_name] = radio_value
            else:
                self.logger.error("Não encontrei o radio 'tipo_xmlcpf' (CPF/CNPJ).")
                return {}

            # ordenação: reaproveita o que já estiver marcado na tela
            ord_name = sel.css('input[type="radio"][name="ordenacao"][checked]::attr(name)').get()
            ord_value = sel.css('input[type="radio"][name="ordenacao"][checked]::attr(value)').get()
            if ord_name and ord_value:
                formdata[ord_name] = ord_value

            self.logger.info(
                f"[CNPJ] usando campos: filtroCpfRequest='{filtro_hidden_name}', "
                f"filtroCPF2='{filtro_visivel_name}', tipo='{radio_name}={radio_value}', "
                f"ordenacao='{ord_name}={ord_value}'"
            )
            return formdata

        # ================== FIM HELPERS ==================

        # 1) buscas por número (mantém o que já funcionava)
        for numero in self.numeros:
            fd = build_formdata_numero(response, form_xpath, numero)
            if not fd:
                self.logger.error("Não encontrei campos para submeter por número.")
                continue
            self.logger.info(f"Submetendo form (Nº do processo): campo(s)={list(fd.keys())}")
            yield scrapy.FormRequest.from_response(
                response,
                formxpath=form_xpath,
                formdata=fd,
                encoding="latin1",
                callback=self.parse_busca,
                meta={"consulta": numero},
            )

        # 2) busca por CNPJ
        if self.cnpj:
            only_digits = re.sub(r"\D", "", self.cnpj or "")
            fd_cnpj = build_formdata_cnpj(response, form_xpath, only_digits)
            if fd_cnpj:
                self.logger.info(f"Submetendo form (CNPJ): {only_digits}")
                yield scrapy.FormRequest.from_response(
                    response,
                    formxpath=form_xpath,
                    formdata=fd_cnpj,
                    encoding="latin1",
                    callback=self.parse_busca,
                    meta={"consulta": only_digits},
                    dont_filter=True,
                )
            else:
                self.logger.error("Não consegui montar formdata para CNPJ.")



    def _submit_query(self, response, form_xpath, numero=None, cnpj=None):
        """
        Envia o formulário real da página. Dá preferência aos campos corretos de
        'Nº do processo' e 'CPF/CNPJ', evitando cair em campos como OAB.
        """
        sel = response.xpath(form_xpath)

        def pick_by_candidates(candidates):
            # procura por name / id que contenham exatamente os termos preferidos
            for c in candidates:
                # por name
                n = sel.css(f'input[name*="{c}"]::attr(name)').get()
                if n:
                    return n
                # por id
                n = sel.css(f'input[id*="{c}"]::attr(name)').get() or sel.css(f'input[id*="{c}"]::attr(id)').get()
                if n:
                    return n
            return None

        formdata = {}

        # 1) número do processo – tente padrões comuns do site
        numero_field = None
        if numero:
            numero_field = pick_by_candidates([
                # preferidos (evitar OAB)
                "filtro_processo_numero",
                "filtro_numero_processo",
                "numero_processo",
                # genéricos (fallbacks — ainda assim evitamos explicitamente 'oab')
                "processo", "numero", "num_processo", "nprocesso", "n_processo",
            ])
            # proteção: se achou algo com 'oab' no nome/id, desconsidere
            if numero_field and "oab" in numero_field.lower():
                numero_field = None

            if numero_field:
                formdata[numero_field] = numero
                self.logger.info(f"Buscando por número usando campo '{numero_field}': {numero}")
            else:
                self.logger.error("Não encontrei campo para 'Nº do processo' no formulário.")
                # continua, talvez este submit seja pelo CNPJ

        # 2) CNPJ – tente padrões comuns
        cnpj_field = None
        if cnpj:
            cnpj_field = pick_by_candidates([
                "filtro_processo_cnpj",
                "cpf_cnpj", "cnpj",
                "filtro_cnpj",
            ])
            if cnpj_field:
                formdata[cnpj_field] = cnpj
                self.logger.info(f"Buscando por CNPJ usando campo '{cnpj_field}': {cnpj}")
            else:
                self.logger.error("Não encontrei campo para 'CNPJ' no formulário.")

        if not formdata:
            self.logger.error("Nenhum campo válido encontrado para submeter (número/CNPJ).")
            return

        # Envia com from_response para respeitar action/method e hidden fields
        yield scrapy.FormRequest.from_response(
            response,
            formxpath=form_xpath,
            formdata=formdata,
            dont_click=True,
            callback=self.parse_busca,
        )


    def parse_busca(self, response):
        # 0) Mensagens de erro comuns da consulta
        texto = response.text
        erro_msgs = [
            "Nenhum campo do filtro foi informado",
            "O Número do Processo informado não é valido",
            "Nenhum registro foi encontrado"
        ]
        if any(msg in texto for msg in erro_msgs):
            self.logger.warning("Página de resultado com mensagem de erro/sem dados.")
            # ainda salvo HTML pra debugging
            ident = response.meta.get("consulta") or "consulta_erro"
            from pathlib import Path
            Path("data/html").mkdir(parents=True, exist_ok=True)
            fname = f"data/html/busca_{ident}_erro.html"
            try:
                with open(
                    fname, "w",
                    encoding=response.encoding or "utf-8",
                    errors="ignore"
                ) as f:
                    f.write(response.text)
                self.logger.info(f"HTML de erro salvo em {fname}")
            except Exception as e:
                self.logger.debug(f"Não consegui salvar HTML de erro: {e}")
            return

        # 1) DETALHES direto? (mantém sua heurística antiga)
        upper = texto.upper()
        looks_like_details = ("RELATOR" in upper) or ("AUTUA" in upper)
        if looks_like_details:
            ident = response.meta.get("consulta") or "desconhecido"
            from pathlib import Path
            Path("data/html").mkdir(parents=True, exist_ok=True)
            fname = f"data/html/detalhe_{ident}.html"
            try:
                with open(
                    fname, "w",
                    encoding=response.encoding or "utf-8",
                    errors="ignore"
                ) as f:
                    f.write(response.text)
                self.logger.info(f"HTML de detalhes salvo em: {fname}")
            except Exception as e:
                self.logger.warning(f"Erro ao salvar HTML de detalhes: {e}")
            # reaproveita o parse_processo que você já tem
            yield from self.parse_processo(response)
            return

        # 2) NÃO é detalhe → é lista. Salva HTML da lista para depuração.
        ident = response.meta.get("consulta") or "consulta"
        try:
            from pathlib import Path
            Path("data/html").mkdir(parents=True, exist_ok=True)
            with open(
                f"data/html/busca_{ident}.html", "w",
                encoding=response.encoding or "utf-8",
                errors="ignore"
            ) as f:
                f.write(response.text)
            self.logger.info(f"HTML de lista salvo em data/html/busca_{ident}.html")
        except Exception as e:
            self.logger.debug(f"Não consegui salvar HTML da lista: {e}")

        # 3) Tenta pegar links de processo na TABELA de resultados
        from urllib.parse import urljoin
        import re

        # só dentro da tabela .consulta_resultados e ignorando RSS / push / etc
        hrefs = response.css(
            "table.consulta_resultados a[href^='/processo/']::attr(href)"
        ).getall()
        # remove rss
        hrefs = [h for h in hrefs if "/rss/" not in h]

        count_links = 0
        padrao_num = re.compile(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}")

        for href in hrefs:
            m = padrao_num.search(href)
            numero = m.group(0) if m else None
            url = urljoin(response.url, href)
            count_links += 1
            self.logger.info(f"Seguindo link de processo: {url} (numero={numero})")
            yield scrapy.Request(
                url,
                callback=self.parse_processo,
                meta={"numero": numero} if numero else None
            )

        # 4) Fallback: se por algum motivo não pegou link nenhum, tenta regex no HTML
        if count_links == 0:
            nums = set(padrao_num.findall(texto))
            if nums:
                self.logger.info(
                    f"Encontrados {len(nums)} número(s) na lista via regex. "
                    f"Reconsultando por número…"
                )
                for num in nums:
                    # usa o fluxo por número que você já tinha (_resubmit_by_number)
                    yield scrapy.Request(
                        url=self.start_urls[0],
                        callback=self._resubmit_by_number,
                        meta={"numero": num},
                        dont_filter=True,
                    )
            else:
                self.logger.info(
                    "Nenhum link ou número de processo detectado na lista. "
                    "Verifique o layout e seletores."
                )

        # 5) paginação (a lista tem 1 2 3 4 > >>)
        next_href = response.xpath(
            "//table[contains(@class,'consulta_paginas')]"
            "//a[contains(., '>') or contains(., 'Próxima') or contains(., 'Próximo')]/@href"
        ).get()
        if next_href:
            self.logger.info(f"Encontrado link de próxima página: {next_href}")
            yield response.follow(next_href, callback=self.parse_busca)






    def parse_processo(self, response):
        """
        Extrai: numero_processo, numero_legado, data_autuacao, envolvidos, relator, movimentacoes.
        Heurística robusta para TRF5 (v4.4.x).
        """

        def norm(s: str) -> str:
            return " ".join((s or "").replace("\xa0", " ").split())

        # ---------- Número do processo / Número legado ----------
        numero_processo = self._first_text(response, [
            "//*[contains(translate(normalize-space(.), 'NÚMEROº', 'NUMEROO')) "
            "and contains(translate(normalize-space(.), 'PROCESSO', 'PROCESSO'), 'NUMERO DO PROCESSO')]/following::td[1]/text()",
            "//*[contains(normalize-space(.), 'Nº do processo')]/following::td[1]/text()",
            "//*[contains(normalize-space(.), 'Número do processo')]/following::td[1]/text()",
        ])

        # regex fallback
        if not numero_processo:
            full_txt = " ".join(response.xpath("//body//text()").getall())
            m = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", full_txt)
            if m:
                numero_processo = m.group(0)

        numero_legado = self._first_text(response, [
            "//*[contains(translate(normalize-space(.), 'LEGADO', 'LEGADO'), 'LEGADO')]/following::td[1]/text()",
            "//*[contains(translate(normalize-space(.), 'ANTIGO', 'ANTIGO'), 'ANTIGO')]/following::td[1]/text()",
        ]) or ""

        # ---------- Relator ----------
        relator = self._first_text(response, [
            "//*[contains(translate(normalize-space(.), 'RELATOR', 'RELATOR'), 'RELATOR')]/following::td[1]//text()",
            "//*[contains(translate(normalize-space(.), 'RELATOR(A)', 'RELATOR(A)'), 'RELATOR')]/following::td[1]//text()",
        ])
        if relator:
            relator = norm(relator)

        # ---------- Data de Autuação / Distribuição ----------
        data_autuacao_txt = self._first_text(response, [
            "//*[contains(translate(normalize-space(.), 'AUTUAÇÃO', 'AUTUACAO'), 'AUTUACAO')]/following::td[1]/text()",
            "//*[contains(translate(normalize-space(.), 'DATA DE AUTUAÇÃO', 'DATA DE AUTUACAO'))]/following::td[1]/text()",
            "//*[contains(translate(normalize-space(.), 'DISTRIBUIÇÃO', 'DISTRIBUICAO') "
            "or contains(translate(normalize-space(.), 'DISTRIBUICAO', 'DISTRIBUICAO'), 'DISTRIBUICAO'))]/following::td[1]/text()",
        ])
        data_autuacao = parse_br_datetime(data_autuacao_txt) if data_autuacao_txt else None

        if not data_autuacao:
            # fallback por regex (pega a 1a data bem formada do bloco superior)
            header_txt = " ".join(response.xpath("//body//text()").getall())
            m = re.search(r"\b(\d{2}/\d{2}/\d{4})(?:\s+\d{2}:\d{2})?", header_txt)
            if m:
                data_autuacao = parse_br_datetime(m.group(1))

        # ---------- Envolvidos (Partes e papéis) ----------
        envolvidos = []

        # tenta uma tabela de partes
        partes_table = response.xpath(
            "("
            "//table[.//th[contains(translate(., 'PARTE', 'parte'), 'parte')] or .//caption[contains(., 'Parte')]]"
            "|"
            "//table[.//th[contains(translate(., 'PAPEL', 'papel'), 'papel')] or .//th[contains(translate(., 'NOME', 'nome'), 'nome')]]"
            ")[1]"
        )

        def limpar_nome(nome: str) -> str:
            # remove sufixos tipo " - OAB/UFxxxxx" ou " - CE006397"
            nome = re.sub(r"\s*-\s*OAB[^|,\n\r]*", "", nome, flags=re.I)
            nome = re.sub(r"\s*-\s*[A-Z]{2}\d+[A-Z]?", "", nome, flags=re.I)
            return norm(nome)

        if partes_table:
            for tr in partes_table.xpath(".//tr[td]"):
                tds = tr.xpath("./td")
                if len(tds) >= 2:
                    papel = norm("".join(tds[0].xpath(".//text()").getall()))
                    nome = norm("".join(tds[1].xpath(".//text()").getall()))
                    if papel and nome:
                        envolvidos.append(Envolvido(papel=papel, nome=limpar_nome(nome)))

        # fallback textual: "Papel: Nome"
        if not envolvidos:
            blob = " ".join(response.xpath("//body//text()").getall())
            for papel, nome in re.findall(
                r"\b(Autor|Autora|Réu|Ré|Reu|Apelante|Apelado|Impetrante|Impetrado|Agravante|Agravado)\b\s*[:\-]\s*([^|\n\r]+)",
                blob, flags=re.I
            ):
                envolvidos.append(Envolvido(papel=norm(papel).title(), nome=limpar_nome(nome)))

        # ---------- Movimentações ----------
        movimentacoes = []
        mov_tables = response.xpath(
            "//table[.//th[contains(translate(., 'DATA', 'data'), 'data')] and "
            ".//th[contains(translate(., 'MOVIMENTA', 'movimenta'), 'movimenta')]]"
            "| //table[.//td[contains(.,'/')]]"
        )

        # percorre todas as <tr>, mas só aceita se a 1ª célula COMEÇAR com dd/mm/aaaa
        date_re = re.compile(r"^\s*\d{2}/\d{2}/\d{4}(?:\s+\d{2}:\d{2})?\s*$")
        for tab in mov_tables:
            for tr in tab.xpath(".//tr[td]"):
                first_cell = norm("".join(tr.xpath("./td[1]//text()").getall()))
                if not first_cell:
                    continue
                # valida estritamente como data (evita capturar OAB / códigos)
                if not (date_re.match(first_cell) or re.match(r"^\s*\d{2}/\d{2}/\d{4}", first_cell)):
                    continue
                texto = norm("".join(tr.xpath("./td[position()>1]//text()").getall()))
                if not texto:
                    continue
                dt = parse_br_datetime(first_cell)
                movimentacoes.append(Movimentacao(data=dt, texto=texto))

        # se ainda vazio, fallback por blocos "data - texto"
        if not movimentacoes:
            body_lines = [norm(x) for x in response.xpath("//body//text()").getall()]
            for i, line in enumerate(body_lines):
                if re.match(r"^\d{2}/\d{2}/\d{4}", line):
                    # junta algumas linhas seguintes como descrição
                    desc = " ".join(body_lines[i+1:i+3]).strip()
                    if desc:
                        dt = parse_br_datetime(line.split()[0])
                        movimentacoes.append(Movimentacao(data=dt, texto=desc))

        # --------- Monta item ---------
        item = ProcessoItem(
            numero_processo=numero_processo or "",
            numero_legado=numero_legado or "",
            data_autuacao=data_autuacao,
            envolvidos=envolvidos,
            relator=relator,
            movimentacoes=movimentacoes,
            fonte_url=response.url,
        )
        yield item




    def _first_text(self, response, selectors):
        """Aceita CSS ou XPath, sem erro de sintaxe."""
        def norm(s):
            return " ".join((s or "").replace("\xa0", " ").split())

        for sel in selectors or []:
            sel = (sel or "").strip()
            if not sel:
                continue
            try:
                if sel.startswith("/") or sel.startswith(".//") or sel.startswith("//") or sel.startswith("("):
                    val = response.xpath(sel).get()
                else:
                    if sel.endswith("::text"):
                        val = response.css(sel).get()
                    else:
                        val = response.css(sel).xpath("string(.)").get()
            except Exception:
                continue
            if val:
                return norm(val)
        return None

    def _resubmit_by_number(self, response):
        """Reenvia a busca por 'Nº do processo' para um número extraído da lista por CNPJ."""
        numero = response.meta.get("numero")
        if not numero:
            return

        # localiza o form original que posta pra cp.do
        form = None
        for f in response.css("form"):
            action = (f.attrib.get("action") or "").lower()
            if "cp.do" in action:
                form = f
                break
        if not form:
            self.logger.error("Não encontrei o formulário para re-submeter por número.")
            return

        form_xpath = form.root.getroottree().getpath(form.root)

        # replica o builder que já funcionava para número
        sel = response.xpath(form_xpath)

        num_field = sel.css('input[name="filtro"]::attr(name)').get()
        if not num_field:
            num_field = sel.xpath(
                ".//*[contains(., 'Nº do processo')]/following::input[@type='text'][1]/@name"
            ).get()
        if not num_field:
            num_field = sel.css('input[type="text"]::attr(name)').get()

        # escolhe o radio cujo label contenha "processo"
        radio_name = None
        radio_value = None
        for r in sel.css('input[type="radio"]'):
            r_id = r.attrib.get("id")
            label_txt = ""
            if r_id:
                label_txt = sel.xpath(f'.//label[@for="{r_id}"]//text()').get() or ""
            else:
                label_txt = r.xpath('following-sibling::text()[1]').get() or ""
            if "processo" in (label_txt or "").lower():
                radio_name = r.attrib.get("name")
                radio_value = r.attrib.get("value")
                break
        if not radio_name or not radio_value:
            first_radio = sel.css('input[type="radio"]')
            if first_radio:
                radio_name = first_radio.attrib.get("name")
                radio_value = first_radio.attrib.get("value")

        formdata = {}
        if num_field:
            formdata[num_field] = numero
        if radio_name and radio_value:
            formdata[radio_name] = radio_value

        self.logger.info(f"Re-submetendo por número extraído da lista: {numero}")
        yield scrapy.FormRequest.from_response(
            response,
            formxpath=form_xpath,
            formdata=formdata,
            encoding="latin1",
            callback=self.parse_busca,
            meta={"consulta": numero},
            dont_click=True,
        )

    def _safe_name(self, s: str) -> str:
        import re as _re
        return _re.sub(r"[^0-9A-Za-z_.-]+", "_", s or "consulta")
