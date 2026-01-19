
import logging
import sys
from faster_whisper import download_model

# Setup logging to stdout
logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)

print("Starting manual download check...")
model_path = download_model("deepdml/faster-whisper-large-v3-turbo-ct2", cache_dir=None)
print(f"Model checked/downloaded to: {model_path}")
