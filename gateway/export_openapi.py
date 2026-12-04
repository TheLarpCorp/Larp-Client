"""Write openapi.json next to this file:  python export_openapi.py"""
import json
from pathlib import Path

from app.main import app

Path(__file__).with_name("openapi.json").write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
print("wrote openapi.json")
