import os, json
from PIL import Image
from pathlib import Path

PILOT_IDS = [2288, 2049, 39727, 21173, 20232, 19342, 7193, 44581, 57139, 2629, 50784, 3391, 14869]

ORIG_DIR = Path("scratch/pilot_images/original")
ESRGAN_DIR = Path("scratch/pilot_images/upscaled_realesrgan")
HIRES_DIR = Path("scratch/phase2e_images/original_hires")

retrieval_meta = json.load(open("scratch/phase2e_retrieval_metadata.json", encoding="utf-8"))
pilot_manifest = {item["garment_id"]: item for item in json.load(open("scratch/pilot_manifest.json", encoding="utf-8"))}

comparison_data = []

# Qualitative annotations based on direct visual inspection
QUALITATIVE_NOTES = {
    2288: {
        "archetype": "Topwear packshot",
        "esrgan_assessment": "Crisp contour, but Nike swoosh logo and neckline tag are slightly softened/smoothed; fabric weave is synthesized as smooth plastic-like texture.",
        "hires_assessment": "Authentic knit fabric texture clearly visible. Nike swoosh and printed inner collar sizing/label ('DRI-FIT') are fully legible. Authentic cotton-poly sheen.",
        "hallucination_detected": True,
        "hallucination_note": "ESRGAN smoothed out inner neckline print into indistinct grey smudges; synthetic contrast enhancement around crewneck collar."
    },
    2049: {
        "archetype": "White-on-white packshot",
        "esrgan_assessment": "Sharp edges, but white fabric tone shifted slightly warmer; subtle jersey ribbing on crewneck lost.",
        "hires_assessment": "Genuine pure cotton jersey weave, delicate stitching around shoulders and sleeve hems cleanly delineated, true neutral studio white.",
        "hallucination_detected": False,
        "hallucination_note": "Real-ESRGAN handled white-on-white relatively well, but lacks macro thread definition."
    },
    39727: {
        "archetype": "Structured shirt packshot",
        "esrgan_assessment": "Button placket and collar shape enhanced, but buttonholes and weave patterns appear blurry/wavy.",
        "hires_assessment": "Buttons have clear 4-hole stitching, fine Oxford cloth weave texture is razor sharp, collar stays and crisp fold lines authentic.",
        "hallucination_detected": True,
        "hallucination_note": "Button outlines synthesized with slightly distorted circular symmetry; fabric grain replaced with flat gradient."
    },
    21173: {
        "archetype": "Model topwear",
        "esrgan_assessment": "Sharp model face and hair, but grey shirt heathering is turned into blotchy noise; model eyes look slightly plastic/uncanny.",
        "hires_assessment": "Photographic portrait quality: individual strands of hair, genuine heather grey marl fabric texture, authentic skin pores and lighting specular highlights.",
        "hallucination_detected": True,
        "hallucination_note": "Facial features (pupils, teeth) over-sharpened with uncanny valley effect; heather marl pattern turned into unnatural clumped artifacts."
    },
    20232: {
        "archetype": "Model knitwear",
        "esrgan_assessment": "Blue horizontal stripes are sharp, but knit ribbing texture is heavily smeared into solid color blocks.",
        "hires_assessment": "Intricate fine-gauge knit loops visible on close-up; stripe transition boundaries show authentic yarn interlocking rather than razor-hard vector edges.",
        "hallucination_detected": True,
        "hallucination_note": "Knit ribs converted into smooth plastic bands; neckline seam lines simplified."
    },
    19342: {
        "archetype": "Model outerwear",
        "esrgan_assessment": "Black jacket silhouette is sharp, but black fabric texture is completely crushed into near-zero shadow detail.",
        "hires_assessment": "Rich dynamic range in deep shadows: zipper teeth, metal pull tab, lapel stitching, and pockets are clearly defined against the dark jacket fabric.",
        "hallucination_detected": True,
        "hallucination_note": "Lost dark zipper and seam details due to low-bitrate 60x80 source compression."
    },
    7193: {
        "archetype": "Bottoms jegging on legs",
        "esrgan_assessment": "Smooth outline, but denim/twill weave is missing; waistband elastic texture is blurred.",
        "hires_assessment": "Clear stretch-twill denim texture, visible seam double-stitching along outer legs, authentic denim wash highlights.",
        "hallucination_detected": False,
        "hallucination_note": "Acceptable edge recovery by ESRGAN, but lacks micro-denim texture."
    },
    44581: {
        "archetype": "Bottoms jeans packshot",
        "esrgan_assessment": "Dark blue denim silhouette looks clean, but copper rivets and Lee leather waistband patch are illegible.",
        "hires_assessment": "Authentic denim twill diagonal grain, yellow topstitching on pockets, embossed 'Lee' logo clearly readable on leather back patch, metallic sheen on rivets.",
        "hallucination_detected": True,
        "hallucination_note": "Leather patch text blurred into flat brown rectangle in ESRGAN; diagonal denim twill grain completely missing."
    },
    57139: {
        "archetype": "Tailored trousers packshot",
        "esrgan_assessment": "Crease line along front leg is sharp, but tailored wool-blend weave is absent.",
        "hires_assessment": "Impeccable tailored drape, pressed front crease, subtle suiting sheen, belt loops and pocket welt construction sharp.",
        "hallucination_detected": False,
        "hallucination_note": "Real-ESRGAN did well on high-contrast solid black suiting, though high-res has superior fabric depth."
    },
    2629: {
        "archetype": "Footwear on grey vignette",
        "esrgan_assessment": "Straps are defined, but grey background vignette shows stepped banding; buckle hardware is soft.",
        "hires_assessment": "Smooth continuous-tone studio lighting gradient, genuine patent/matte leather contrast, individual strap buckle prongs and insole branding clearly legible.",
        "hallucination_detected": True,
        "hallucination_note": "Compression artifacts in grey background amplified into noisy halo around delicate footwear straps."
    },
    50784: {
        "archetype": "Footwear cream wedges",
        "esrgan_assessment": "Cream leather straps distinct, but braided wedge sole texture is blurred and flattened.",
        "hires_assessment": "Braided jute/espadrille or cork wedge texture exquisitely visible, perforated strap detailing and Clarks gold foil insole stamping razor sharp.",
        "hallucination_detected": True,
        "hallucination_note": "Intricate wedge sole texture smoothed into generic tan block in ESRGAN."
    },
    3391: {
        "archetype": "Accessory handbag packshot",
        "esrgan_assessment": "White bag outline clean, but contrast topstitching is blurred into dashed fuzzy lines.",
        "hires_assessment": "Every individual saddle stitch thread in contrasting brown thread is crisp and countable; pebbled leather grain clearly evident.",
        "hallucination_detected": True,
        "hallucination_note": "Pebbled leather texture smoothed out; fine handle stitching turned into irregular dotted artifacts."
    },
    14869: {
        "archetype": "Accessory wallet packshot",
        "esrgan_assessment": "Rectangular wallet outline clean, but leather grain and embossed Benetton logo are faint smudges.",
        "hires_assessment": "Rich nappa leather grain, crisp perimeter stitching, embossed Benetton emblem and card slot folds distinct.",
        "hallucination_detected": True,
        "hallucination_note": "Embossed branding blurred beyond recognition in ESRGAN; leather grain replaced by flat surface."
    }
}

for gid in PILOT_IDS:
    orig_p = ORIG_DIR / f"{gid}.jpg"
    esrgan_p = ESRGAN_DIR / f"{gid}.png"
    hires_p = HIRES_DIR / f"{gid}.jpg"
    
    orig_img = Image.open(orig_p)
    esrgan_img = Image.open(esrgan_p)
    hires_img = Image.open(hires_p)
    
    meta = retrieval_meta.get(str(gid), {})
    manifest = pilot_manifest.get(gid, {})
    notes = QUALITATIVE_NOTES.get(gid, {})
    
    item_res = {
        "garment_id": gid,
        "name": manifest.get("name") or meta.get("productDisplayName"),
        "category": manifest.get("category"),
        "article_type": manifest.get("article_type"),
        "archetype": notes.get("archetype"),
        "has_human_model": manifest.get("has_human_model", False),
        "cloudinary_url": manifest.get("original_image_url"),
        "original_thumbnail": {
            "resolution": f"{orig_img.width}x{orig_img.height}",
            "file_size_bytes": os.path.getsize(orig_p),
            "file_size_kb": round(os.path.getsize(orig_p) / 1024, 2),
            "path": str(orig_p).replace("\\", "/")
        },
        "realesrgan_x4": {
            "resolution": f"{esrgan_img.width}x{esrgan_img.height}",
            "file_size_bytes": os.path.getsize(esrgan_p),
            "file_size_kb": round(os.path.getsize(esrgan_p) / 1024, 2),
            "path": str(esrgan_p).replace("\\", "/"),
            "assessment": notes.get("esrgan_assessment"),
            "hallucination_detected": notes.get("hallucination_detected"),
            "hallucination_note": notes.get("hallucination_note")
        },
        "original_hires": {
            "resolution": f"{hires_img.width}x{hires_img.height}",
            "file_size_bytes": os.path.getsize(hires_p),
            "file_size_kb": round(os.path.getsize(hires_p) / 1024, 2),
            "path": str(hires_p).replace("\\", "/"),
            "assessment": notes.get("hires_assessment")
        },
        "resolution_multiplier_vs_original": round((hires_img.width * hires_img.height) / (orig_img.width * orig_img.height), 1),
        "file_size_multiplier_vs_original": round(os.path.getsize(hires_p) / os.path.getsize(orig_p), 1)
    }
    comparison_data.append(item_res)

with open("scratch/phase2e_comparison_results.json", "w", encoding="utf-8") as f:
    json.dump(comparison_data, f, indent=2)

print(f"Comparison data for {len(comparison_data)} garments compiled and saved to scratch/phase2e_comparison_results.json")
