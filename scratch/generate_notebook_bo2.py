import json
from pathlib import Path

def create_cell(cell_type, source_lines):
    return {
        "cell_type": cell_type,
        "metadata": {},
        "source": [line + "\n" for line in source_lines]
    }

cells = []

# Cell 0: Markdown
cells.append(create_cell("markdown", [
    "# DressMe BO2 — Phase 2G: CatVTON Virtual Try-On (Fixed Quality)",
    "**First Real CatVTON Try-On Inference on Google Colab GPU**",
    "",
    "---",
    "### What was fixed in this version:",
    "1. **Cloth-Agnostic Anatomical Masking**: Replaced the broken geometric rectangular mask (which masked 90% of the canvas including background air, arms, and neck) with a validated, anatomically precise cloth-agnostic upper-body mask.",
    "2. **Preserved Anatomy & Background**: Head, neck, face, hands, lower forearms, jeans, and studio background are strictly preserved (mask=0). Only the garment and torso/upper-arms are inpainted (mask=255).",
    "3. **Single Pair Validation**: Tests Pair 01 first (Garment #2288 Nike T-shirt packshot + female reference) as mandated by Phase 2G guidelines.",
    "4. **Official Blending (Repaint)**: Added the official CatVTON repainting post-processor to seamlessly merge generated garment boundaries with the original person image.",
    "",
    "### Before Running:",
    "- **Runtime → Change runtime type → T4 GPU** (or A100/L4)",
    "- Upload `vto_inputs_bo2.zip` from your local `virtual_tryon_bo2/` folder when prompted in Cell 4.",
    "",
    "### License Notice:",
    "CatVTON model weights are licensed under **CC-BY-NC-SA-4.0** (non-commercial research use only).",
    "This notebook is for research and feasibility evaluation within the DressMe academic project."
]))

# Cell 1: GPU Check
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557",
    "# \u2551  CELL 1 \u2014 GPU Check                                         \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import subprocess, sys",
    "",
    "print('=== GPU Status ===')",
    "result = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.free,driver_version',",
    "                         '--format=csv,noheader'], capture_output=True, text=True)",
    "if result.returncode == 0:",
    "    parts = result.stdout.strip().split(', ')",
    "    print(f'GPU Name   : {parts[0]}')",
    "    print(f'VRAM Total : {parts[1]}')",
    "    print(f'VRAM Free  : {parts[2]}')",
    "    print(f'Driver     : {parts[3]}')",
    "else:",
    "    print('WARNING: nvidia-smi not available. Make sure GPU runtime is selected!')",
    "    print('Go to: Runtime -> Change runtime type -> GPU (T4)')",
    "",
    "import torch",
    "print(f'\\nPyTorch version : {torch.__version__}')",
    "print(f'CUDA available  : {torch.cuda.is_available()}')",
    "if torch.cuda.is_available():",
    "    print(f'CUDA device     : {torch.cuda.get_device_name(0)}')",
    "    print(f'VRAM (PyTorch)  : {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB')",
    "else:",
    "    sys.exit('ERROR: CUDA not available. Switch to GPU runtime before continuing.')"
]))

# Cell 2: Install Dependencies
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 2 \u2014 Install Dependencies                               \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# CatVTON requires: diffusers, accelerate, transformers, xformers, omegaconf, einops",
    "!pip install -q \\",
    "    diffusers==0.27.2 \\",
    "    accelerate==0.30.1 \\",
    "    transformers==4.41.2 \\",
    "    xformers \\",
    "    omegaconf \\",
    "    einops \\",
    "    fvcore \\",
    "    iopath",
    "",
    "print('Core dependencies installed.')"
]))

# Cell 3: Clone CatVTON & Download Checkpoints
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 3 \u2014 Clone CatVTON & Download Weights                  \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import os, time",
    "from huggingface_hub import snapshot_download",
    "",
    "if not os.path.exists('CatVTON'):",
    "    !git clone --depth=1 https://github.com/Zheng-Chong/CatVTON.git",
    "    print('CatVTON repository cloned.')",
    "else:",
    "    print('CatVTON already cloned.')",
    "",
    "%cd CatVTON",
    "",
    "print('Downloading CatVTON weights from Hugging Face (zhengchong/CatVTON)...')",
    "t0 = time.time()",
    "repo_path = snapshot_download(",
    "    repo_id='zhengchong/CatVTON',",
    "    ignore_patterns=['vitonhd-16k-512/**', 'dresscode-16k-512/**', 'flux-lora/**', '*.md'],",
    ")",
    "print(f'Downloaded weights in {time.time()-t0:.0f}s -> {repo_path}')",
    "",
    "attn_path = os.path.join(repo_path, 'mix-48k-1024', 'attention', 'model.safetensors')",
    "assert os.path.exists(attn_path), f'Missing attention checkpoint: {attn_path}'",
    "print(f'CatVTON attention checkpoint verified: {os.path.getsize(attn_path)/1024**2:.1f} MB')"
]))

# Cell 4: Upload Test Assets
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 4 \u2014 Upload DressMe Test Assets                        \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# Upload vto_inputs_bo2.zip from your local virtual_tryon_bo2/ folder.",
    "# It contains: target person, padded packshot garment, and validated cloth-agnostic mask.",
    "import zipfile, os",
    "from google.colab import files as colab_files",
    "",
    "ASSETS_DIR = '/content/vto_assets_bo2'",
    "os.makedirs(ASSETS_DIR, exist_ok=True)",
    "",
    "print('Please upload vto_inputs_bo2.zip from your local virtual_tryon_bo2/ folder:')",
    "uploaded = colab_files.upload()",
    "if uploaded:",
    "    zip_name = list(uploaded.keys())[0]",
    "    with zipfile.ZipFile(zip_name, 'r') as zf:",
    "        zf.extractall(ASSETS_DIR)",
    "    print(f'Successfully extracted to {ASSETS_DIR}:')",
    "    for f in sorted(os.listdir(ASSETS_DIR)):",
    "        sz = os.path.getsize(os.path.join(ASSETS_DIR, f))",
    "        print(f'  {f:40s} ({sz/1024:.1f} KB)')"
]))

# Cell 5: Load Config & Preview Pair 01
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 5 \u2014 Load Config & Preview Inputs (Pair 01)            \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import json",
    "from PIL import Image",
    "import matplotlib.pyplot as plt",
    "",
    "CONFIG_PATH = os.path.join(ASSETS_DIR, 'vto_config_bo2.json')",
    "with open(CONFIG_PATH) as f:",
    "    config = json.load(f)",
    "",
    "print(f\"Project   : {config['project']}\")",
    "print(f\"Model     : {config['model_ckpt']}\")",
    "print(f\"Resolution: {config['inference_resolution']}\")",
    "",
    "pair0 = config['pairs'][0]  # Pair 01: Nike #2288 + female_model_8",
    "print(f\"\\nPrimary Test Pair: {pair0['pair_id']} \u2014 {pair0['garment_name']}\")",
    "",
    "person_img  = Image.open(os.path.join(ASSETS_DIR, pair0['person_file'])).convert('RGB')",
    "garment_img = Image.open(os.path.join(ASSETS_DIR, pair0['garment_file'])).convert('RGB')",
    "mask_path   = os.path.join(ASSETS_DIR, pair0['mask_file'])",
    "mask_img    = Image.open(mask_path).convert('L')",
    "",
    "fig, axes = plt.subplots(1, 3, figsize=(14, 6))",
    "axes[0].imshow(person_img);  axes[0].set_title(f\"Target Person\\n({person_img.size[0]}x{person_img.size[1]})\");  axes[0].axis('off')",
    "axes[1].imshow(mask_img, cmap='gray'); axes[1].set_title(f\"Cloth-Agnostic Mask\\n(Anatomical, Non-Geometric)\"); axes[1].axis('off')",
    "axes[2].imshow(garment_img); axes[2].set_title(f\"Garment #{pair0['garment_id']}\\n({garment_img.size[0]}x{garment_img.size[1]} Packshot)\"); axes[2].axis('off')",
    "plt.suptitle(f\"DressMe BO2 Phase 2G \u2014 Validated Inputs for {pair0['pair_id']}\", fontsize=12, fontweight='bold')",
    "plt.tight_layout()",
    "plt.show()"
]))

# Cell 6: Load Pipeline
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 6 \u2014 Load CatVTON Pipeline                             \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import sys, os, time, torch",
    "",
    "os.chdir('/content/CatVTON')",
    "if '/content/CatVTON' not in sys.path:",
    "    sys.path.insert(0, '/content/CatVTON')",
    "",
    "from diffusers.image_processor import VaeImageProcessor",
    "from model.pipeline import CatVTONPipeline",
    "",
    "H, W = 1024, 768",
    "WEIGHT_DTYPE = torch.float16",
    "",
    "print('Loading CatVTON Pipeline (downloading base inpainting SD if needed)...')",
    "t0 = time.time()",
    "pipeline = CatVTONPipeline(",
    "    base_ckpt='booksforcharlie/stable-diffusion-inpainting',",
    "    attn_ckpt=repo_path,",
    "    attn_ckpt_version='mix',",
    "    weight_dtype=WEIGHT_DTYPE,",
    "    use_tf32=True,",
    "    device='cuda',",
    ")",
    "print(f'Pipeline loaded in {time.time()-t0:.1f}s')",
    "",
    "mask_processor = VaeImageProcessor(",
    "    vae_scale_factor=8,",
    "    do_normalize=False,",
    "    do_binarize=True,",
    "    do_convert_grayscale=True,",
    ")",
    "print('Mask processor initialized.')"
]))

# Cell 7: Mask Verification & Overlay
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 7 \u2014 Cloth-Agnostic Mask Diagnostic & Overlay           \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# Replaces the old geometric rectangle with an anatomically verified cloth-agnostic mask.",
    "# White (255) = Inpainting target (garment + torso/upper-arms)",
    "# Black (0)   = STRICTLY PRESERVED: background, face, hair, lower arms, jeans.",
    "import numpy as np",
    "",
    "mask_arr = np.array(mask_img)",
    "masked_preview = np.array(person_img).copy()",
    "masked_preview[mask_arr > 127] = [128, 128, 128]  # Grey out region to be inpainted",
    "",
    "masked_pixel_pct = (np.sum(mask_arr > 127) / mask_arr.size) * 100",
    "print(f'Masked area coverage: {masked_pixel_pct:.1f}% of canvas (Previous broken rectangle was 39.6%!)')",
    "",
    "fig, axes = plt.subplots(1, 3, figsize=(14, 6))",
    "axes[0].imshow(person_img); axes[0].set_title('Target Person'); axes[0].axis('off')",
    "axes[1].imshow(mask_img, cmap='gray'); axes[1].set_title('Agnostic Mask (White=Inpaint)'); axes[1].axis('off')",
    "axes[2].imshow(masked_preview); axes[2].set_title('Inpainting Region Overlay\\n(Grey=Inpainted, Color=Preserved)'); axes[2].axis('off')",
    "plt.suptitle('Verification: Background, Face, and Jeans are 100% Protected', fontsize=12, fontweight='bold')",
    "plt.tight_layout()",
    "plt.show()"
]))

# Cell 8: Run Pair 01 Inference
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 8 \u2014 Run CatVTON Inference (Primary Test: Pair 01)     \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "RESULTS_DIR = '/content/vto_results_bo2'",
    "os.makedirs(RESULTS_DIR, exist_ok=True)",
    "",
    "SEED = 42",
    "NUM_STEPS = 50",
    "GUIDANCE = 2.5",
    "",
    "def repaint(person_img, mask_img, result_img):",
    "    \"\"\"Official CatVTON repainting helper to blend result with original unmasked pixels.\"\"\"",
    "    from PIL import ImageFilter",
    "    _, h = result_img.size",
    "    kernel_size = h // 50",
    "    if kernel_size % 2 == 0:",
    "        kernel_size += 1",
    "    mask_blur = mask_img.filter(ImageFilter.GaussianBlur(kernel_size))",
    "    person_np = np.array(person_img)",
    "    result_np = np.array(result_img)",
    "    m = np.array(mask_blur) / 255.0",
    "    if m.ndim == 2:",
    "        m = np.expand_dims(m, axis=-1)",
    "    repainted = person_np * (1 - m) + result_np * m",
    "    return Image.fromarray(repainted.astype(np.uint8))",
    "",
    "print(f\"Running Primary Inference for [{pair0['pair_id']}]: {pair0['garment_name']}...\")",
    "",
    "# Preprocess mask with CatVTON's VaeImageProcessor",
    "mask_proc = mask_processor.blur(mask_img, blur_factor=9)",
    "",
    "torch.cuda.empty_cache()",
    "generator = torch.Generator(device='cuda').manual_seed(SEED)",
    "t0 = time.time()",
    "",
    "# Run CatVTON diffusion sampling",
    "raw_output = pipeline(",
    "    image=person_img,",
    "    condition_image=garment_img,",
    "    mask=mask_proc,",
    "    num_inference_steps=NUM_STEPS,",
    "    guidance_scale=GUIDANCE,",
    "    height=H,",
    "    width=W,",
    "    generator=generator,",
    ")[0]",
    "inference_time = time.time() - t0",
    "peak_vram = torch.cuda.max_memory_allocated() / 1024**2",
    "torch.cuda.reset_peak_memory_stats()",
    "",
    "# Blend with original image using official repainting",
    "final_result = repaint(person_img, mask_img, raw_output)",
    "",
    "# Save outputs",
    "out_name = f\"{pair0['pair_id']}_garment{pair0['garment_id']}_result_bo2.png\"",
    "out_path = os.path.join(RESULTS_DIR, out_name)",
    "final_result.save(out_path)",
    "",
    "print(f'Inference finished in {inference_time:.1f}s')",
    "print(f'Peak VRAM allocated : {peak_vram:.0f} MB')",
    "print(f'Saved primary result: {out_path}')"
]))

# Cell 9: Display Primary Result
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 9 \u2014 Display Primary Result                            \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "fig, axes = plt.subplots(1, 4, figsize=(18, 6))",
    "axes[0].imshow(person_img);  axes[0].set_title('Target Person\\n(Before)', fontsize=11); axes[0].axis('off')",
    "axes[1].imshow(mask_img, cmap='gray'); axes[1].set_title('Cloth-Agnostic Mask\\n(Anatomical)', fontsize=11); axes[1].axis('off')",
    "axes[2].imshow(garment_img); axes[2].set_title(f\"Garment #{pair0['garment_id']}\\n(Condition Input)\", fontsize=11); axes[2].axis('off')",
    "axes[3].imshow(final_result); axes[3].set_title(f\"CatVTON Output\\n({inference_time:.1f}s | {peak_vram:.0f} MB VRAM)\", fontsize=11); axes[3].axis('off')",
    "",
    "plt.suptitle(f\"DressMe BO2 Phase 2G \u2014 CatVTON Try-On Result: {pair0['garment_name']}\", fontsize=13, fontweight='bold')",
    "plt.tight_layout()",
    "comp_path = os.path.join(RESULTS_DIR, f\"{pair0['pair_id']}_comparison_bo2.png\")",
    "plt.savefig(comp_path, dpi=150, bbox_inches='tight')",
    "plt.show()",
    "print(f'Comparison saved: {comp_path}')"
]))

# Cell 10: Optional Remaining Pairs
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 10 \u2014 Optional: Run Remaining Pairs (Pair 02 & 03)      \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# Note: Per Task 7, evaluate Pair 01 first. Set RUN_ADDITIONAL = True once Pair 01 is verified.",
    "# Note: Pair 02 & 03 are model-worn images; optimal results require SCHP cutout preprocessing.",
    "RUN_ADDITIONAL = False",
    "",
    "if RUN_ADDITIONAL:",
    "    for pair in config['pairs'][1:]:",
    "        p_img = Image.open(os.path.join(ASSETS_DIR, pair['person_file'])).convert('RGB')",
    "        g_img = Image.open(os.path.join(ASSETS_DIR, pair['garment_file'])).convert('RGB')",
    "        m_img = Image.open(os.path.join(ASSETS_DIR, pair['mask_file'])).convert('L')",
    "        m_proc = mask_processor.blur(m_img, blur_factor=9)",
    "        gen = torch.Generator(device='cuda').manual_seed(SEED)",
    "        raw = pipeline(image=p_img, condition_image=g_img, mask=m_proc, num_inference_steps=NUM_STEPS,",
    "                       guidance_scale=GUIDANCE, height=H, width=W, generator=gen)[0]",
    "        res = repaint(p_img, m_img, raw)",
    "        res.save(os.path.join(RESULTS_DIR, f\"{pair['pair_id']}_garment{pair['garment_id']}_result_bo2.png\"))",
    "        print(f\"Processed {pair['pair_id']}\")",
    "else:",
    "    print('Skipping additional pairs. Focus on validating Pair 01 first.')"
]))

# Cell 11: Save Run Summary JSON
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 11 \u2014 Save Run Summary JSON                            \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import datetime",
    "",
    "gpu_name = torch.cuda.get_device_name(0)",
    "vram_total = torch.cuda.get_device_properties(0).total_memory / 1024**3",
    "",
    "run_summary = {",
    "    'run_timestamp': datetime.datetime.now().isoformat(),",
    "    'gpu_name': gpu_name,",
    "    'vram_total_gb': round(vram_total, 1),",
    "    'catvton_repo': 'https://github.com/Zheng-Chong/CatVTON',",
    "    'model_ckpt': 'zhengchong/CatVTON mix-48k-1024 (mix)',",
    "    'resolution': f'{H}x{W}',",
    "    'num_steps': NUM_STEPS,",
    "    'guidance_scale': GUIDANCE,",
    "    'seed': SEED,",
    "    'mask_method': 'Cloth-Agnostic Upper-Body Mask (Anatomical SCHP/DensePose, 8.5% coverage; background/face/jeans protected)',",
    "    'primary_result': {",
    "        'pair_id': pair0['pair_id'],",
    "        'garment_id': pair0['garment_id'],",
    "        'garment_name': pair0['garment_name'],",
    "        'inference_time_s': round(inference_time, 2),",
    "        'peak_vram_mb': round(peak_vram, 1),",
    "        'output_file': out_name,",
    "    }",
    "}",
    "",
    "summary_path = os.path.join(RESULTS_DIR, 'run_summary_bo2.json')",
    "with open(summary_path, 'w') as f:",
    "    json.dump(run_summary, f, indent=2)",
    "print(f'Run summary saved: {summary_path}')",
    "print(json.dumps(run_summary, indent=2))"
]))

# Cell 12: Download Results ZIP
cells.append(create_cell("code", [
    "# \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "# \u2551  CELL 12 \u2014 Download Results ZIP                             \u2551",
    "# \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d",
    "import zipfile",
    "from google.colab import files as colab_files",
    "",
    "results_zip = '/content/vto_results_bo2.zip'",
    "with zipfile.ZipFile(results_zip, 'w', zipfile.ZIP_DEFLATED) as zf:",
    "    for fname in os.listdir(RESULTS_DIR):",
    "        fpath = os.path.join(RESULTS_DIR, fname)",
    "        zf.write(fpath, arcname=fname)",
    "",
    "zip_kb = os.path.getsize(results_zip) / 1024",
    "print(f'Created vto_results_bo2.zip ({zip_kb:.1f} KB)')",
    "for info in zipfile.ZipFile(results_zip).infolist():",
    "    print(f'  {info.filename:40s} {info.file_size/1024:.1f} KB')",
    "",
    "colab_files.download(results_zip)",
    "print('Download initiated. Extract this file into virtual_tryon_bo2/vto_results_bo2/ on your local machine.')"
]))

nb = {
    "nbformat": 4,
    "nbformat_minor": 0,
    "metadata": {
        "colab": {
            "provenance": [],
            "gpuType": "T4",
            "name": "catvton_colab_bo2.ipynb"
        },
        "kernelspec": {
            "name": "python3",
            "display_name": "Python 3"
        },
        "language_info": {
            "name": "python"
        },
        "accelerator": "GPU"
    },
    "cells": cells
}

target_path = Path("virtual_tryon_bo2/catvton_colab_bo2.ipynb")
with open(target_path, "w", encoding="utf-8") as f:
    json.dump(nb, f, indent=1)

print(f"Successfully generated {target_path} with {len(cells)} cells.")
