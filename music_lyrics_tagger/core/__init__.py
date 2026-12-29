from pathlib import Path

import yaml

config_path = Path.home() / ".config" / "music-lyrics-tagger" / "config.yaml"

with open(config_path, "r") as file:
    app_config = yaml.safe_load(file)
