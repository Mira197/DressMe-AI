"""Resume a public Hugging Face weight in bounded ranges, then verify its SHA-256.

Useful on connections that truncate long downloads. Uses the official Hub cache,
never changes model contents and never prints signed download URLs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import time

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / '.env')


def main():
    from huggingface_hub import get_hf_file_metadata, hf_hub_url
    from huggingface_hub.constants import HF_HUB_CACHE
    import httpx
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model')
    parser.add_argument('filename')
    args = parser.parse_args()
    metadata = get_hf_file_metadata(hf_hub_url(args.model, args.filename))
    digest, size = metadata.etag, metadata.size
    if not digest or not re.fullmatch('[0-9a-f]{64}', digest) or not size:
        raise ValueError('Expected SHA-256 metadata for an LFS model weight')
    cache = Path(HF_HUB_CACHE) / ('models--' + args.model.replace('/', '--')) / 'blobs'
    cache.mkdir(parents=True, exist_ok=True)
    destination = cache / digest
    if destination.exists() and destination.stat().st_size == size:
        print('Verified-size weight already in Hub cache', flush=True)
        return
    parts = cache / (digest + '.parts')
    parts.mkdir(exist_ok=True)
    chunk_size = 2 * 1024 * 1024
    ranges = [(i, start, min(start + chunk_size, size) - 1)
              for i, start in enumerate(range(0, size, chunk_size))]

    def download(part):
        index, start, end = part
        path = parts / str(index)
        if path.exists() and path.stat().st_size == end - start + 1:
            return index
        for attempt in range(5):
            try:
                with httpx.Client(timeout=40, follow_redirects=True) as client:
                    response = client.get(metadata.location, headers={'Range': f'bytes={start}-{end}'})
                response.raise_for_status()
                if response.status_code != 206 or response.headers.get('content-range') != f'bytes {start}-{end}/{size}':
                    raise ValueError('Server did not return the requested byte range')
                if len(response.content) != end - start + 1:
                    raise ValueError('Incomplete range')
                temporary = path.with_suffix('.tmp')
                temporary.write_bytes(response.content)
                temporary.replace(path)
                return index
            except (httpx.HTTPError, ValueError):
                if attempt == 4:
                    raise RuntimeError(f'Range {index} failed after five attempts') from None
                time.sleep(min(attempt + 1, 4))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for count, _ in enumerate(pool.map(download, ranges), 1):
            if count % 20 == 0 or count == len(ranges):
                print(f'{count}/{len(ranges)} ranges complete', flush=True)
    temporary = destination.with_suffix('.verified-download')
    checksum = hashlib.sha256()
    with temporary.open('wb') as output:
        for index, _, _ in ranges:
            data = (parts / str(index)).read_bytes()
            checksum.update(data)
            output.write(data)
    if checksum.hexdigest() != digest or temporary.stat().st_size != size:
        raise RuntimeError('Weight checksum mismatch; cache not activated')
    temporary.replace(destination)
    # Remove only range files created by this downloader after verified activation.
    for index, _, _ in ranges:
        (parts / str(index)).unlink()
    parts.rmdir()
    print(f'Weight verified: {size} bytes, SHA-256 {digest}', flush=True)


if __name__ == '__main__':
    main()
