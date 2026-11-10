# BO1 Aya — real V9 full deployment

Verified on Windows, Python 3.12.10 / PyTorch 2.8.0 CPU / Transformers 5.19.0.
No inference downloads. No retraining. V7 and V9-G bytes are hash-pinned.

Run from this folder using the BO1 interpreter with existing dependencies:

    python inference.py --image C:/photos/shirt.png --output C:/outputs/new-shirt.glb --device cpu

The output must not exist. Original mesh, segmented photo, processed input,
UV atlas and provenance remain beside the output. Do not put private inputs
or generated GLBs in Git. No SQLite, Qdrant, LangGraph or Groq is required.

The model/ folder inside the historical V5 export is a local carrier of the
original frozen TSR components, not a V7 replacement. Before inference the
loader replaces block15, post_processor and decoder with exact V7 tensors,
then replaces decoder with V9-G, all strict=True. The unchanged export also
supplies architecture and DINO configuration. Its V5 README/metadata describes
that historical carrier, not the final V9 engine.

The UV algorithm is extracted from notebook cell 112. The visible front is
photographic; sides and rear repeat a synthetic patch. This is not recovered
back-view truth or physically correct cloth. Segmentation keeps only the
largest connected component: disconnected accessories may be lost. Projection
and orientation constants are garment-specific and need visual checking.

requirements.txt records tested versions, not an automatic installation step.
torchmcubes is native. The existing compiled Windows CPython 3.12 CPU extension
and its Python wrapper are included in dependencies/bo1_aya_native_cpu, not a
wheel. Use only with compatible Windows/PyTorch 2.8.0 ABI. Other OS/Python
environments must build the original torchmcubes dependency, not download a
different V9 checkpoint. GPU execution has not been verified in this package.
Do not replace global dependencies blindly. Keep the original TSR license.

The validation report is from a new white-shirt photograph, not the floral
reference. It establishes functional reconstruction/export, not general
geometric accuracy. No reference GLB or photograph is included as a fallback.
