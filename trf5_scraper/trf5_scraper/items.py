from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime

@dataclass
class Envolvido:
    papel: str
    nome: str

@dataclass
class Movimentacao:
    data: Optional[datetime]
    texto: str

@dataclass
class ProcessoItem:
    numero_processo: str
    numero_legado: str
    data_autuacao: Optional[datetime]
    envolvidos: List[Envolvido] = field(default_factory=list)
    relator: Optional[str] = None
    movimentacoes: List[Movimentacao] = field(default_factory=list)
    fonte_url: Optional[str] = None
