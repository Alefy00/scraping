import os
import json
from datetime import datetime
from itemadapter import ItemAdapter

class JsonLinesPipeline:
    """
    Grava JSON Lines em ./data/trf5_processos.jl (1 item por linha).
    Datas são serializadas em ISO8601.
    """
    def open_spider(self, spider):
        os.makedirs("data", exist_ok=True)
        self.fp = open("data/trf5_processos.jl", "a", encoding="utf-8")

    def close_spider(self, spider):
        self.fp.close()

    def _default(self, o):
        if isinstance(o, datetime):
            return o.isoformat()
        return str(o)

    def process_item(self, item, spider):
        adapter = ItemAdapter(item)
        line = json.dumps(adapter.asdict(), ensure_ascii=False, default=self._default)
        self.fp.write(line + "\n")
        return item


class MongoPipeline:
    """
    Salva itens em MongoDB se MONGO_URI estiver definido (env ou settings).
    DB padrão: 'trf5', coleção: 'processos'.
    """
    def __init__(self, mongo_uri=None, mongo_db=None):
        self.mongo_uri = mongo_uri or os.getenv("MONGO_URI")
        self.mongo_db = mongo_db or os.getenv("MONGO_DB", "trf5")
        self.enabled = bool(self.mongo_uri)

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            mongo_uri=crawler.settings.get("MONGO_URI"),
            mongo_db=crawler.settings.get("MONGO_DB"),
        )

    def open_spider(self, spider):
        if not self.enabled:
            return
        import pymongo  # lazy import
        self.client = pymongo.MongoClient(self.mongo_uri)
        self.db = self.client[self.mongo_db]
        self.col = self.db["processos"]
        self.col.create_index("numero_processo")
        self.col.create_index("numero_legado")

    def close_spider(self, spider):
        if not self.enabled:
            return
        self.client.close()

    def process_item(self, item, spider):
        if not self.enabled:
            return item
        data = ItemAdapter(item).asdict()
        selector = {
            "numero_processo": data.get("numero_processo"),
            "fonte_url": data.get("fonte_url"),
        }
        self.col.update_one(selector, {"$set": data}, upsert=True)
        return item
