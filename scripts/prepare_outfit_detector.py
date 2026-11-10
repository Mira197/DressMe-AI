"""Cache the pinned official detector using standard HTTPS and verified weights."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
from ai.vision.outfit_detector import DETECTOR_ID, DETECTOR_REVISION


def main():
    folder = Path(__file__).resolve().parents[1] / 'models' / 'outfit_detector' / DETECTOR_REVISION
    folder.mkdir(parents=True, exist_ok=True)
    with urlopen(f'https://huggingface.co/api/models/{DETECTOR_ID}/tree/{DETECTOR_REVISION}', timeout=30) as response:
        entries = {entry['path']: entry for entry in json.load(response)}
    files = ['config.json', 'preprocessor_config.json', 'tokenizer_config.json', 'special_tokens_map.json',
             'tokenizer.json', 'vocab.txt', 'added_tokens.json', 'model.safetensors']
    for name in files:
        entry = entries[name]
        target = folder / name
        if target.exists() and target.stat().st_size == entry['size']:
            continue
        temporary = folder / f'{name}.partial'
        digest = hashlib.sha256()
        print(f'Downloading {name} ({entry["size"] // 1024 // 1024} MB)', flush=True)
        with urlopen(f'https://huggingface.co/{DETECTOR_ID}/resolve/{DETECTOR_REVISION}/{name}', timeout=60) as response:
            with temporary.open('wb') as handle:
                downloaded, milestone = 0, 0
                while chunk := response.read(1024 * 1024):
                    handle.write(chunk); digest.update(chunk); downloaded += len(chunk)
                    if downloaded // (50 * 1024 * 1024) > milestone:
                        milestone = downloaded // (50 * 1024 * 1024)
                        print(f'{downloaded // 1024 // 1024} / {entry["size"] // 1024 // 1024} MB', flush=True)
        if temporary.stat().st_size != entry['size']:
            raise ValueError(f'Incomplete file: {name}')
        if entry.get('lfs') and digest.hexdigest() != entry['lfs']['oid']:
            raise ValueError(f'Checksum mismatch: {name}')
        temporary.replace(target)
    print('Outfit detector cache ready.', flush=True)


if __name__ == '__main__':
    main()
