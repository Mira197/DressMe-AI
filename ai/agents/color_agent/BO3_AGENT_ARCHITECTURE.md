# BO3 Personal Color Analysis Agent

BO3 uses a hybrid agent architecture:

```text
User image
    |
Deterministic perception
    |-- Face detection
    |-- MediaPipe landmarks
    |-- BiSeNet parsing
    |-- RGB/LAB/HSV extraction
    |
Typed LangGraph state
    |
Qdrant profile retrieval
    |
Optional Groq LLM with bound BO3 tools
    |-- ToolNode execution when a tool call is requested
    |-- Structured reasoning over profile and memory
    |
Validated final palette
```

## Components

- **Perception:** existing OpenCV, MediaPipe, and BiSeNet modules remain the
  source of visual facts.
- **Tools:** LangChain tools in `tools/` wrap the existing BO3 functions.
- **Memory:** `bo3_color_profiles` is the only Qdrant collection used.
- **Reasoning:** Groq is optional and receives structured profile/retrieval data.
- **State:** `ColorAnalysisState` carries perception, embeddings, retrieval,
  messages, warnings, and a bounded tool trace.
- **Fallbacks:** MediaPipe, BiSeNet, Qdrant, LLM, and color resolution failures
  retain the existing deterministic fallbacks.

The LLM never receives raw images, masks, or complete embeddings, and it never
overrides detected skin tone, undertone, hair color, eye color, or contrast.

## Smart Capture Quality & Adaptive Re-analysis

Before costly perception, BO3 evaluates the input with deterministic OpenCV
metrics: brightness, dark/bright pixel ratios, Laplacian blur variance, face
visibility, face size, and left/right face lighting uniformity. LangGraph routes
usable captures into perception and rejects unreliable captures with a recapture
request. This prevents poor lighting, blur, or an unusable face from propagating
errors into color estimation. The LLM does not calculate or override these
metrics.

```text
Camera / Upload
      |
Capture Quality Tool
      |
   usable?
   /     \
 NO       YES
 |         |
Retake   Perception -> BiSeNet -> Color Analysis -> Qdrant -> LLM -> Palette
```

Academic formulation:

> Before performing personal color analysis, the BO3 agent evaluates the
> reliability of the input image using deterministic computer vision metrics.
> LangGraph then dynamically routes the workflow either toward the analysis
> pipeline or toward an adaptive recapture request.
