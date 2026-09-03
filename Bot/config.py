import os
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VERSAO = "3.0.0"

with open(os.path.join(BASE_DIR, "palavras.json"), "r", encoding="utf-8") as f:
    banco = json.load(f)
