import os
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IDS_GARTIC = [487328045275938828]
VERSAO = "2.5.0"

with open(os.path.join(BASE_DIR, "palavras.json"), "r", encoding="utf-8") as f:
    banco = json.load(f)
