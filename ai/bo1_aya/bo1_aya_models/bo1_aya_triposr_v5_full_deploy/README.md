# DressMe-AI — TripoSR V5

This bundle contains the FULL fine-tuned TripoSR V5 model.

Contents:
- model/model.ckpt: full model state_dict
- model/config.yaml: TripoSR architecture configuration
- dino_config/config.json: DINO tokenizer configuration
- source/tsr/: TripoSR Python implementation
- inference.py: local image-to-GLB inference
- requirements.txt: Python dependencies

The original TripoSR weights and the fine-tuned V5
post_processor/decoder weights are already merged.

Installation:
1. Create a compatible Python/PyTorch environment.
2. Install requirements.txt.
3. Install torchmcubes and its build dependencies,
   following the TripoSR project's installation instructions.
4. On Linux/Colab, run:

python inference.py --image garment.png --output garment.glb

The model weights and tokenizer configuration are packaged
locally; inference does not need Hugging Face downloads.

A CUDA GPU is recommended.

IMPORTANT:
The observed V5 improvement concerns RGB validation MSE.
Better 3D geometry has not yet been established.
