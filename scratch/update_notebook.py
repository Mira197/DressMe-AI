import json

nb_path = 'notebooks/qwen_visual_audit_bo2.ipynb'
with open(nb_path, encoding='utf-8') as f:
    nb = json.load(f)

for cell in nb['cells']:
    if cell.get('id') == 'load-model':
        cell['source'] = [
            "from transformers import (\n",
            "    Qwen2_5_VLForConditionalGeneration,\n",
            "    AutoProcessor,\n",
            "    BitsAndBytesConfig,\n",
            ")\n",
            "import torch\n",
            "\n",
            "MODEL_ID = 'Qwen/Qwen2.5-VL-3B-Instruct'\n",
            "\n",
            "print(f'Loading {MODEL_ID} in 4-bit...')\n",
            "bnb_config = BitsAndBytesConfig(\n",
            "    load_in_4bit=True,\n",
            "    bnb_4bit_quant_type='nf4',\n",
            "    bnb_4bit_compute_dtype=torch.float16,\n",
            "    bnb_4bit_use_double_quant=True,\n",
            ")\n",
            "\n",
            "model = Qwen2_5_VLForConditionalGeneration.from_pretrained(\n",
            "    MODEL_ID,\n",
            "    quantization_config=bnb_config,\n",
            "    device_map='auto',\n",
            "    torch_dtype=torch.float16,\n",
            ")\n",
            "# Limit visual tokens per image to optimize T4 VRAM and inference throughput (~1.5s/image)\n",
            "min_pixels = 256 * 28 * 28\n",
            "max_pixels = 768 * 28 * 28\n",
            "processor = AutoProcessor.from_pretrained(MODEL_ID, min_pixels=min_pixels, max_pixels=max_pixels)\n",
            "\n",
            "print('Model loaded successfully')\n",
            "print(f'   Device map: {model.hf_device_map}')\n"
        ]
    elif cell.get('id') == 'helpers':
        # Replace query_qwen with process_vision_info support
        current_src = ''.join(cell['source'])
        # Update imports to include process_vision_info
        if "from qwen_vl_utils import process_vision_info" not in current_src:
            current_src = "from qwen_vl_utils import process_vision_info\n" + current_src
        
        # Replace the processor block inside query_qwen
        old_block = """    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(
        text=[text],
        images=[image],
        return_tensors='pt',
        padding=True,
    ).to(model.device)"""

        new_block = """    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    try:
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = processor(
            text=[text],
            images=image_inputs,
            videos=video_inputs,
            padding=True,
            return_tensors='pt',
        ).to(model.device)
    except Exception:
        inputs = processor(
            text=[text],
            images=[image],
            padding=True,
            return_tensors='pt',
        ).to(model.device)"""
        
        if old_block in current_src:
            current_src = current_src.replace(old_block, new_block)
            
        cell['source'] = [line + '\n' for line in current_src.splitlines()]

with open(nb_path, 'w', encoding='utf-8') as f:
    json.dump(nb, f, indent=1, ensure_ascii=False)

print("Updated notebook successfully")

