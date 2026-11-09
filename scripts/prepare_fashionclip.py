"""Cache the pinned official model via standard HTTPS; run before first import."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from ai.vision.fashion_encoder import MODEL_ID, MODEL_REVISION


def main():
    folder = Path(__file__).resolve().parents[1] / 'models' / 'fashionclip' / MODEL_REVISION
    folder.mkdir(parents=True, exist_ok=True)
    with urlopen(f'https://huggingface.co/api/models/{MODEL_ID}/tree/{MODEL_REVISION}', timeout=30) as response:
        entries = {entry['path']: entry for entry in json.load(response)}
    files = ['config.json', 'preprocessor_config.json', 'tokenizer_config.json',
             'special_tokens_map.json', 'tokenizer.json', 'vocab.json', 'merges.txt', 'model.safetensors']
    for name in files:
        entry = entries[name]
        target = folder / name
        if target.exists() and target.stat().st_size == entry['size']:
            continue
        temporary = folder / f'{name}.partial'
        digest = hashlib.sha256()
        print(f'Downloading {name} ({entry["size"] // 1024 // 1024} MB)', flush=True)
        with urlopen(f'https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{name}', timeout=60) as response:
            with temporary.open('wb') as handle:
                downloaded = 0
                milestone = 0
                while chunk := response.read(1024 * 1024):
                    handle.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    if downloaded // (50 * 1024 * 1024) > milestone:
                        milestone = downloaded // (50 * 1024 * 1024)
                        print(f'{downloaded // 1024 // 1024} MB / {entry["size"] // 1024 // 1024} MB', flush=True)
        if temporary.stat().st_size != entry['size']:
            raise ValueError(f'Incomplete file: {name}')
        if entry.get('lfs') and digest.hexdigest() != entry['lfs']['oid']:
            raise ValueError(f'Checksum mismatch: {name}')
        temporary.replace(target)
    print('FashionCLIP cache ready.', flush=True)


if __name__ == '__main__':
    main()
