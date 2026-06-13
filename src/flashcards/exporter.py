from __future__ import annotations
import csv, json, zipfile, sqlite3, hashlib, time, uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
from loguru import logger
from src.database.models import FlashCard
from src.config.settings import settings

class FlashCardExporter:
    def __init__(self, export_dir: Optional[Path] = None):
        self._export_dir = export_dir or settings.export_dir
        self._export_dir.mkdir(parents=True, exist_ok=True)
    def export_csv(self, cards: list[FlashCard]) -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S"); fp = self._export_dir / f"flashcards_{ts}.csv"
        with open(fp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f); w.writerow(["card_type","front","back","tags","disease"])
            for c in cards: w.writerow([c.card_type,c.front,c.back,c.tags or "",c.disease.name if c.disease else ""])
        logger.info(f"CSV: {fp}"); return fp
    def export_json(self, cards: list[FlashCard]) -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S"); fp = self._export_dir / f"flashcards_{ts}.json"
        data = [{"id":c.id,"card_type":c.card_type,"front":c.front,"back":c.back,"tags":json.loads(c.tags) if c.tags else [],"disease":c.disease.name if c.disease else "","created":c.created_time.isoformat() if c.created_time else ""} for c in cards]
        with open(fp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"JSON: {fp}"); return fp
    def export_anki_apkg(self, cards: list[FlashCard]) -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S"); fp = self._export_dir / f"flashcards_{ts}.apkg"
        try:
            import genanki; import random
            mid = random.randrange(1<<30, 1<<31); did = random.randrange(1<<30, 1<<31)
            model = genanki.Model(mid, "医学影像学闪卡", fields=[{"name":"Front"},{"name":"Back"},{"name":"Tags"},{"name":"Disease"}], templates=[{"name":"Card 1","qfmt":"{{Front}}","afmt":"{{FrontSide}}<hr>{{Back}}"}])
            deck = genanki.Deck(did, "医学影像学")
            for c in cards:
                t = c.tags or ""; d = c.disease.name if c.disease else ""
                deck.add_note(genanki.Note(model=model, fields=[c.front, c.back, t, d]))
            genanki.Package(deck).write_to_file(str(fp))
            logger.info(f"APKG(genanki): {fp} ({len(cards)} cards)"); return fp
        except ImportError:
            dbp = fp.parent / f"_temp_{int(time.time())}.anki2"
            conn = sqlite3.connect(str(dbp)); c = conn.cursor()
            c.execute("CREATE TABLE col (id INTEGER PRIMARY KEY, ver INTEGER, conf TEXT, models TEXT, decks TEXT, dconf TEXT, tags TEXT)")
            c.execute("INSERT INTO col VALUES(1,20240927,'{}','{}','{}','{}','{}')")
            c.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY,guid TEXT,mid INTEGER,mod INTEGER,usn INTEGER,tags TEXT,flds TEXT,sfld TEXT,csum INTEGER,flags INTEGER,data TEXT)")
            c.execute("CREATE TABLE cards (id INTEGER PRIMARY KEY,nid INTEGER,did INTEGER,ord INTEGER,mod INTEGER,usn INTEGER,type INTEGER,queue INTEGER,due INTEGER,ivl INTEGER,factor INTEGER,reps INTEGER,lapses INTEGER,left INTEGER,odue INTEGER,odid INTEGER,flags INTEGER,data TEXT)")
            c.execute("CREATE TABLE decks (id INTEGER PRIMARY KEY,name TEXT)"); c.execute("INSERT INTO decks VALUES(1,'医学影像学')")
            mid=1; c.execute("CREATE TABLE models (id INTEGER PRIMARY KEY,data TEXT)"); c.execute("INSERT INTO models VALUES(1,'{}')")
            now_i = int(time.time())
            for card in cards:
                nid = int(time.time()*1000) + hash(card.front)%10000; guid = hashlib.md5(card.front.encode()).hexdigest()[:10]
                tags = card.tags or ""; disease = card.disease.name if card.disease else ""
                flds = "".join([card.front, card.back, tags, disease])
                c.execute("INSERT INTO notes VALUES(?,?,?,?,0,?,?,?,0,0,'')", (nid,guid,mid,now_i,tags,flds,card.front[:50]))
                c.execute("INSERT INTO cards VALUES(?,?,?,0,?,0,0,0,0,0,0,0,0,0,0,0,0,0)", (nid+1,nid,1,now_i))
            conn.commit(); conn.close()
            with zipfile.ZipFile(fp, "w", zipfile.ZIP_DEFLATED) as z: z.write(dbp, "collection.anki2"); z.writestr("media", "{}")
            Path(dbp).unlink(); logger.info(f"APKG(simple): {fp} ({len(cards)} cards)"); return fp
    def export_all(self, cards):
        return {"csv": self.export_csv(cards), "json": self.export_json(cards), "apkg": self.export_anki_apkg(cards)}
