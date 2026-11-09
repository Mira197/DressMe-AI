"""Bounded, read-only source validation and private capability-based upload storage."""
import hashlib
import io
import json
import re
import time
import uuid
from pathlib import Path
from threading import RLock
from PIL import Image
from .data.bo4_farah_polyvore_parquet_inspector import _local

MAX_UPLOAD_BYTES = 8*1024*1024
MAX_PIXELS = 16_000_000
TTL_SECONDS = 24*60*60
FORMATS = {'JPEG': ('jpg','image/jpeg'), 'PNG': ('png','image/png'), 'WEBP': ('webp','image/webp')}


class ImageStore:
    def __init__(self, root: Path):
        self.root = _local(root)
        if not self.root.name.startswith('bo4_farah_'):
            raise ValueError('Upload directory must be BO4-prefixed')
        self.lock = RLock()

    def _metadata(self, token):
        if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{32}',token):
            raise FileNotFoundError('unknown_image')
        return _local(self.root/f'bo4_farah_{token}.json')

    def save(self, blob: bytes, media_type: str, *, linked_product=None):
        if not blob or len(blob)>MAX_UPLOAD_BYTES:
            raise ValueError('upload_size_limit')
        try:
            with Image.open(io.BytesIO(blob)) as image:
                fmt, width, height = image.format, image.width, image.height
                if width*height>MAX_PIXELS:
                    raise ValueError('image_pixel_limit')
                image.verify()
            with Image.open(io.BytesIO(blob)) as image:
                image.load()
        except (OSError, Image.DecompressionBombError):
            raise ValueError('invalid_image_bytes') from None
        if fmt not in FORMATS:
            raise ValueError('unsupported_image_format')
        extension, mime = FORMATS[fmt]
        if media_type != mime:
            raise ValueError('image_content_type_mismatch')
        with self.lock:
            self.root.mkdir(exist_ok=True)
            if sum(p.stat().st_size for p in self.root.iterdir() if p.is_file())+len(blob)>256*1024*1024:
                raise ValueError('upload_storage_limit')
            token = uuid.uuid4().hex
            filename = f'bo4_farah_{token}.{extension}'
            record = {'image_id':token,'filename':filename,'media_type':mime,'width':width,'height':height,
                      'sha256':hashlib.sha256(blob).hexdigest(),'created_at':time.time()}
            if linked_product:
                record['linked_product'] = {k:linked_product.get(k) for k in ('title','category','price','currency','metadata_source','attributes')}
            path = _local(self.root/filename)
            try:
                with path.open('xb') as stream:
                    stream.write(blob)
                with self._metadata(token).open('x',encoding='utf-8') as stream:
                    json.dump(record,stream)
            except Exception:
                path.unlink(missing_ok=True)
                raise
        return {k:record[k] for k in ('image_id','media_type','width','height','sha256')} | {'image_url':f'/bo4/images/{token}','expires_in_seconds':TTL_SECONDS}

    def linked_product(self, token):
        self.resolve(token)
        return json.loads(self._metadata(token).read_text(encoding='utf-8')).get('linked_product')

    def resolve(self, token):
        with self._metadata(token).open(encoding='utf-8') as stream:
            record = json.load(stream)
        if record['created_at']+TTL_SECONDS<time.time():
            raise FileNotFoundError('image_expired')
        path = _local(self.root/record['filename'])
        if path.parent != self.root or not path.name.startswith('bo4_farah_') or not path.is_file():
            raise FileNotFoundError('unknown_image')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream,'sha256').hexdigest()
        if digest != record['sha256']:
            raise ValueError('stored_image_integrity_error')
        return path, record['media_type']

    def delete(self, token):
        with self.lock:
            meta = self._metadata(token)
            with meta.open(encoding='utf-8') as stream:
                record = json.load(stream)
            path = _local(self.root/record['filename'])
            if path.parent != self.root or not path.name.startswith('bo4_farah_'):
                raise ValueError('invalid_storage_record')
            path.unlink(missing_ok=True)
            meta.unlink()

    def cleanup_expired(self):
        """Explicit cleanup affects only generated records inside this upload store."""
        if not self.root.exists():
            return 0
        removed = 0
        for meta in self.root.glob('bo4_farah_*.json'):
            with meta.open(encoding='utf-8') as stream:
                record = json.load(stream)
            if record['created_at']+TTL_SECONDS<time.time():
                self.delete(record['image_id'])
                removed += 1
        return removed
