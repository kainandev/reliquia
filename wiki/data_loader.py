"""
Carrega wiki/data/wiki.json (gerado por tools/build_wiki.py) e guarda na memória.
Se o arquivo mudar (novo deploy com dados regerados), é lido de novo na próxima página.
"""
import json
import os

DATA_FILE = os.path.join(os.path.dirname(__file__), 'data', 'wiki.json')

_cached_data = None
_cached_modification_time = None


def wiki_data():
    global _cached_data, _cached_modification_time
    modification_time = os.path.getmtime(DATA_FILE)
    if _cached_data is None or modification_time != _cached_modification_time:
        with open(DATA_FILE, encoding='utf-8') as data_file:
            _cached_data = json.load(data_file)
        _cached_modification_time = modification_time
    return _cached_data


def find_by_id(items, wanted_id, key='id'):
    for item in items:
        if item.get(key) == wanted_id:
            return item
    return None
