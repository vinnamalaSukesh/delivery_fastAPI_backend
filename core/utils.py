import json
import os

class Translator:
    def __init__(self):
        self.translations = {}
        self.load_translations()
        self.base_dir = os.path.dirname(__file__) 
        
    def load_translations(self):
        path = os.path.join(os.path.dirname(__file__), 'common/locals')
        
        for filename in os.listdir(path):
            if filename.endswith(".json"):
                lang = filename.split(".")[0]
                with open(os.path.join(path, filename), "r", encoding="utf-8") as f:
                    self.translations[lang] = json.load(f)

    def t(self, key: str, lang: str = "en", **kwargs):
        lang_data = self.translations.get(lang, self.translations.get("en", {}))
        text = lang_data.get(key, key)
        
        for k, v in kwargs.items():
            text = text.replace(f"{{{{{k}}}}}", str(v))
        return text

translator = Translator()