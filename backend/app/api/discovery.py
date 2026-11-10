import io
import logging
import json
import time
from urllib.error import HTTPError, URLError
from pydantic import BaseModel, Field, ValidationError, field_validator
from urllib.request import urlopen
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from uuid import NAMESPACE_URL, uuid5, UUID

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Query
from PIL import Image, ImageOps, UnidentifiedImageError

from backend.app.services.discovery import CATEGORIES, IMAGE_DIR, PROJECT_ROOT, get_store
from backend.app.services.search_constraints import constraints_for, genders_for, GENDER_TERMS, COLOR_TERMS
from ai.vision.outfit_detector import KINDS, COLORS, crop_box, preview, get_outfit_detector

router = APIRouter()
logger = logging.getLogger(__name__)
MAX_BYTES = 10 * 1024 * 1024
jobs = {"state": "idle", "imported": 0, "target": 0, "error": None}
jobs_lock = RLock()
executor = ThreadPoolExecutor(max_workers=1)
audit_job = {'state': 'idle', 'processed': 0, 'total': 0}
AUDIT_DIR = PROJECT_ROOT / 'data' / 'processed' / 'color-audit'


@router.get('/capabilities')
def detector_capabilities():
    from ai.vision.outfit_detector import capabilities
    return capabilities()


def decode_image(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("Image exceeds 10 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 20_000_000:
                raise ValueError("Image exceeds 20 megapixels.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("The image cannot be read.") from error


@router.get("/status")
def status():
    with jobs_lock:
        job = dict(jobs)
    return {**get_store().status(), "job": job}


@router.post("/search")
def search(text: str = Form("", max_length=500), image: UploadFile | None = File(None),
           category: str = Form(""), limit: int | None = Form(None, ge=1),
           image_weight: float = Form(0.7, ge=0, le=1),
           required_color: str = Form(''),
           left: float = Form(0, ge=0, le=1), top: float = Form(0, ge=0, le=1),
           right: float = Form(1, ge=0, le=1), bottom: float = Form(1, ge=0, le=1)):
    if category and category not in CATEGORIES:
        raise HTTPException(422, "Unknown category.")
    if required_color and required_color not in COLOR_TERMS:
        raise HTTPException(422, 'Unknown required color.')
    try:
        picture = decode_image(image.file.read(MAX_BYTES + 1)) if image else None
        if picture is not None:
            if left >= right or top >= bottom:
                raise ValueError("Invalid crop bounds.")
            width, height = picture.size
            box = (int(left * width), int(top * height), int(right * width), int(bottom * height))
            if box[0] >= box[2] or box[1] >= box[3]:
                raise ValueError("Crop is too small.")
            picture = picture.crop(box)
        results = get_store().search(text, picture, category or None, limit, image_weight, required_color=required_color or None)
        from ai.vision.garment_fit import query_fit
        _, requested_fit = query_fit(text)
        types, colors = constraints_for(text)
        if required_color:
            colors = {required_color}
        return {"results": results, "metric": "cosine", "model": "FashionCLIP",
                "applied_filters": {"types": sorted(types), "colors": sorted(colors),
                                    "genders": sorted(genders_for(text)), **({"style":requested_fit} if requested_fit else {})}}
    except ValueError as error:
        raise HTTPException(400, str(error))
    except Exception:
        logger.exception("Discovery search failed")
        raise HTTPException(503, "Search unavailable. Check the model download and retry.")


@router.post("/products")
def add_product(image: UploadFile = File(...), title: str = Form(..., min_length=1, max_length=200),
                category: str = Form(...), color: str = Form("", max_length=80),
                gender: str = Form("")):
    if category not in CATEGORIES or not title.strip():
        raise HTTPException(422, "Provide a name and a valid category.")
    if gender and gender not in GENDER_TERMS:
        raise HTTPException(422, "Unknown catalogue gender label.")
    try:
        picture = decode_image(image.file.read(MAX_BYTES + 1))
        get_store().add([{"title": title.strip(), "category": category, "color": color, "gender": gender,
                         "source": "Your uploaded garments"}], [picture])
        return {"added": 1}
    except ValueError as error:
        raise HTTPException(400, str(error))
    except Exception:
        logger.exception("Product import failed")
        raise HTTPException(503, "Import failed. Check the model download and retry.")


@router.get('/products')
def catalogue(query: str = Query('', max_length=200), category: str = '',
              offset: int = Query(0, ge=0), limit: int = Query(24, ge=1, le=100), review_only: bool = False):
    if category and category not in CATEGORIES:
        raise HTTPException(422, 'Unknown category.')
    return get_store().catalogue(query.strip(), category, offset, limit, review_only)


@router.get('/color-audit')
def color_audit_status():
    with jobs_lock:
        if audit_job['state'] != 'idle':
            return dict(audit_job)
    status_file = AUDIT_DIR / 'status.json'
    if status_file.is_file():
        try:
            result = json.loads(status_file.read_text(encoding='utf-8'))
            if result.get('state') == 'running':
                result.update(state='interrupted', phase='Previous audit was interrupted. Restart to scan the catalogue again.')
            return result
        except (OSError, ValueError):
            pass
    return dict(audit_job)


def run_catalogue_color_audit():
    from backend.app.services.color_audit import run_audit
    def progress(summary):
        with jobs_lock:
            audit_job.update(summary)
    try:
        run_audit(get_store(), AUDIT_DIR, progress)
    except Exception:
        logger.exception('Catalogue color audit failed')
        progress({'state': 'failed', 'phase': 'Audit failed. Existing colors and corrections remain saved; check the API log.'})


@router.post('/color-audit', status_code=202)
def start_color_audit():
    with jobs_lock:
        if audit_job['state'] == 'running' or jobs['state'] == 'running':
            raise HTTPException(409, 'A catalogue import or audit is already running.')
        audit_job.clear()
        audit_job.update(state='running', processed=0, total=get_store().status()['count'], phase='Starting audit')
        executor.submit(run_catalogue_color_audit)
        return dict(audit_job)


class ProductColors(BaseModel):
    color: str = Field(min_length=1, max_length=80)
    secondary_color: str = Field('', max_length=80)


@router.patch('/products/{identity}/colors')
def edit_product_colors(identity: UUID, colors: ProductColors):
    try:
        return {'product': get_store().update_colors(str(identity), colors.color, colors.secondary_color)}
    except KeyError:
        raise HTTPException(404, 'Product not found.')
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.post('/products/{identity}/colors/reset')
def restore_product_colors(identity: UUID):
    try:
        return {'product': get_store().update_colors(str(identity), restore=True)}
    except KeyError:
        raise HTTPException(404, 'Product not found.')


class OutfitPart(BaseModel):
    kind: str
    color: str = ''
    secondary_color: str = ''
    style: str = Field('', max_length=40)
    box: list[float] = Field(min_length=4, max_length=4)

    @field_validator('kind')
    @classmethod
    def valid_kind(cls, value):
        if value not in KINDS:
            raise ValueError('Unsupported garment type.')
        return value

    @field_validator('color', 'secondary_color')
    @classmethod
    def valid_color(cls, value):
        if value and value not in COLOR_TERMS:
            raise ValueError('Unsupported color.')
        return value


def validate_styles(selected):
    from ai.vision.outfit_styles import styles_for
    if any(part.style and part.style not in styles_for(part.kind) for part in selected):
        raise ValueError('Unsupported style for this garment type.')


@router.post('/outfit-feedback')
def outfit_feedback(image: UploadFile = File(...), parts: str = Form('[]', max_length=20000), reset: bool = Form(False)):
    try:
        picture = decode_image(image.file.read(MAX_BYTES+1))
        payload = json.loads(parts)
        if not isinstance(payload,list) or len(payload) > 12:
            raise ValueError('Review at most 12 pieces.')
        selected = [OutfitPart.model_validate(item) for item in payload]
        validate_styles(selected)
        for part in selected:
            crop_box(picture,part.box)
        from ai.vision.outfit_review import save_review
        record = save_review(picture,None if reset else [part.model_dump() for part in selected])
        return {'saved':not reset, 'count':len(selected) if not reset else 0,
                'image_key':record['image_key'], 'scope':'exact_image',
                'message':'Saved locally. No original photo stored and no model retrained.' if not reset else 'Model suggestions restored.'}
    except (ValueError,ValidationError) as error:
        raise HTTPException(400,str(error))
    except OSError:
        logger.exception('Unable to persist outfit corrections')
        raise HTTPException(503,'Unable to save corrections locally. Your current edits are still available.')


@router.post('/analyze-outfit')
def analyze_outfit(image: UploadFile = File(...), refresh: bool = Form(False)):
    try:
        picture = decode_image(image.file.read(MAX_BYTES + 1))
        detector = get_outfit_detector()
        return detector.analyze(picture, refresh=True) if refresh else detector.analyze(picture)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except Exception:
        logger.exception('Outfit analysis failed')
        raise HTTPException(503, 'Image analysis unavailable. Check the outfit detector download and retry.')


@router.post('/search-outfit')
def search_outfit(image: UploadFile = File(...), parts: str = Form(..., max_length=20000),
                  gender: str = Form(''), limit: int | None = Form(None, ge=1),
                  required_color: str = Form('')):
    if gender and gender not in GENDER_TERMS:
        raise HTTPException(422, 'Unknown catalogue gender label.')
    if required_color and required_color not in COLOR_TERMS:
        raise HTTPException(422, 'Unknown required color.')
    try:
        payload = json.loads(parts)
        if not isinstance(payload, list) or not 1 <= len(payload) <= 12:
            raise ValueError('Select between 1 and 12 detected garments.')
        selected = [OutfitPart.model_validate(item) for item in payload]
        validate_styles(selected)
        picture = decode_image(image.file.read(MAX_BYTES + 1))
        # Validate every crop before inference so malformed later parts cannot partially run.
        crops = [crop_box(picture, part.box) for part in selected]
        groups = []
        for index, (part, piece) in enumerate(zip(selected, crops)):
            label, category = KINDS[part.kind]
            color = required_color or part.color
            secondary = part.secondary_color if part.secondary_color != color else ''
            text = ' '.join(value for value in [color, part.style, label, gender] if value)
            results = get_store().search(text, piece, category, limit, .7, secondary_color=secondary or None, style_kind=part.kind, style=part.style or None)
            groups.append({'id': str(index), 'kind': part.kind, 'label': label,
                           'category': category, 'color': color, 'gender': gender,
                           'secondary_color': secondary, 'style': part.style,
                           'strict_fit':bool(part.style), 'strict_style':bool(part.style),
                           'box': part.box, 'preview': preview(piece), 'results': results})
        return {'groups': groups, 'gender': gender}
    except (ValueError, ValidationError) as error:
        raise HTTPException(400, str(error))
    except Exception:
        logger.exception('Outfit search failed')
        raise HTTPException(503, 'Outfit search unavailable. Check the catalogue and model, then retry.')


def category_for(row):
    article = row['articleType'].lower()
    sub = row['subCategory']
    if sub == 'Dress':
        return 'Dresses'
    if article in ['jackets', 'blazers', 'coats', 'rain jacket', 'waistcoat']:
        return 'Outerwear'
    if sub == 'Topwear':
        return 'Tops'
    if sub == 'Bottomwear':
        return 'Bottoms'
    if row['masterCategory'] == 'Footwear':
        return 'Shoes'
    if row['masterCategory'] == 'Accessories':
        return 'Accessories'
    return None


def dataset_bytes(url, max_bytes=None):
    for attempt in range(5):
        try:
            with urlopen(url, timeout=30) as response:
                return response.read() if max_bytes is None else response.read(max_bytes)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            if isinstance(exc, HTTPError) and exc.code not in [408, 429, 500, 502, 503, 504]:
                raise
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 8))


def import_ashraq(limit):
    try:
        records, images = [], []
        count = 0
        offset = 0
        existing = get_store().source_ids('ashraq/fashion-product-images-small')
        while count < limit:
            params = urlencode(dict(dataset='ashraq/fashion-product-images-small',
                                    config='default', split='train', offset=offset, length=100))
            page = json.loads(dataset_bytes(f'https://datasets-server.huggingface.co/rows?{params}'))['rows']
            if not page:
                break
            offset += len(page)
            eligible = [entry['row'] for entry in page if category_for(entry['row'])]
            eligible = eligible[:limit - count]
            pending = [row for row in eligible if str(row['id']) not in existing]
            count += len(eligible) - len(pending)
            with jobs_lock:
                jobs['imported'] = count
            def download(row):
                url = row['image']['src']
                if not url.startswith('https://'):
                    raise ValueError('Expected an HTTPS dataset image.')
                return decode_image(dataset_bytes(url, MAX_BYTES + 1))
            with ThreadPoolExecutor(max_workers=8) as pool:
                pictures = pool.map(download, pending)
                for row, image in zip(pending, pictures):
                    records.append({"id": str(uuid5(NAMESPACE_URL, f"ashraq-fashion:{row['id']}")),
                                    "title": row['productDisplayName'] or row['articleType'],
                                    "category": category_for(row), "color": row['baseColour'] or '',
                                    "article_type": row['articleType'],
                                    "gender": row.get('gender', ''),
                                    "source": "ashraq/fashion-product-images-small",
                                    "source_id": str(row['id'])})
                    images.append(image)
                    if len(records) == 16 or count + len(records) >= limit:
                        count += get_store().add(records, images)
                        records, images = [], []
                        with jobs_lock:
                            jobs['imported'] = count
            if count >= limit:
                break
            if records:
                count += get_store().add(records, images)
                records, images = [], []
                with jobs_lock:
                    jobs['imported'] = count
        if records:
            count += get_store().add(records, images)
        with jobs_lock:
            jobs.update(state='complete', imported=count)
    except Exception:
        logger.exception("Ashraq import failed")
        with jobs_lock:
            jobs.update(state='failed', error='Download or indexing failed. Check the API log and retry.')


@router.post("/import-ashraq", status_code=202)
def start_import(limit: int = Form(200, ge=16, le=5000)):
    with jobs_lock:
        if jobs['state'] == 'running' or audit_job['state'] == 'running':
            raise HTTPException(409, "An import is already running.")
        jobs.update(state='running', imported=0, target=limit, error=None)
        executor.submit(import_ashraq, limit)
        return dict(jobs)
