/** Studio contracts: generated output only, never a benchmark/sample replacement. */
/** Optional reference-only override; normal entry is creation with an empty showroom. */
export const BO1_STUDIO_REFERENCE_ONLY = false
export const BO1_V9X_REFERENCE_SHA256 = "2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4"
export type BO1StudioCheckpoint = {label: string; filename: string; resource: string; format: string}
export type BO1StudioStatus = { available: boolean; device: string; cuda_available: boolean; weights_found: boolean; missing: string[]; warnings: string[]; model: "triposr-v5" | "triposr-v9"; downloads_enabled: false; loaded: boolean; checkpoint?: BO1StudioCheckpoint | null; texture_strategy?: string | null }
export type BO1StudioDemo = {available: boolean; name: "V9-X FINAL"; kind: "reference_asset"; model_url: string | null; uv_available: boolean; embedded_texture: boolean; generated_from_upload: false; filename?: string; sha256?: string; byte_length?: number}
export function bo1AyaStudioDemo(raw: unknown): BO1StudioDemo {
  const value = raw as BO1StudioDemo
  if (!value || typeof value.available !== "boolean" || value.name !== "V9-X FINAL" || value.kind !== "reference_asset" || value.generated_from_upload !== false ||
      typeof value.uv_available !== "boolean" || typeof value.embedded_texture !== "boolean" || value.model_url !== (value.available ? "/api/bo1-aya/3d-studio/demo/model.glb" : null)) throw Error("We could not verify the sample preview")
  return value
}
export type BO1StudioJob = { job_id: string; status: "queued" | "processing" | "completed" | "failed"; stage: string; model: "triposr-v5" | "triposr-v9"; source_sha256: string; created_at: string; model_url: string | null; error: string | null; checkpoint?: BO1StudioCheckpoint | null; artifact_filename?: string; texture_strategy?: string | null; provenance_verified?: boolean; glb_sha256?: string; front_axis?: string; material_profile?: {material: string; texture: string; finish: string}; appearance_completion?: {applied: boolean; hidden: string; fallback?: string | null} }
export type BO1StudioRefinement = { job_id: string; original_sha256: string; source_sha256: string; model_url: string; seconds: number; metrics: { roughness_before: number; roughness_after: number; max_displacement_over_diagonal: number; vertex_colors_preserved: true; topology_preserved: true; accuracy_improvement_established: false } }
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
export function bo1AyaStudioRefinement(raw: unknown, jobId: string): BO1StudioRefinement {
  const value = raw as BO1StudioRefinement, m = value?.metrics
  if (!value || !uuid.test(jobId) || value.job_id !== jobId || value.model_url !== `/api/bo1-aya/3d-studio/jobs/${jobId}/smoothed.glb` ||
      !/^[a-f0-9]{64}$/i.test(value.original_sha256) || !/^[a-f0-9]{64}$/i.test(value.source_sha256) || !Number.isFinite(value.seconds) || value.seconds < 0 ||
      !m || m.vertex_colors_preserved !== true || m.topology_preserved !== true || m.accuracy_improvement_established !== false ||
      ![m.roughness_before,m.roughness_after,m.max_displacement_over_diagonal].every(v => Number.isFinite(v) && v >= 0) || m.max_displacement_over_diagonal > .001001) throw Error("We could not verify this comparison")
  return value
}
export function bo1AyaStudioStatus(raw: unknown): BO1StudioStatus {
  const value = raw as BO1StudioStatus
  if (!value || typeof value.available !== "boolean" || !["triposr-v5", "triposr-v9"].includes(value.model) || value.downloads_enabled !== false ||
    !Array.isArray(value.missing) || !Array.isArray(value.warnings) || [...value.missing, ...value.warnings].some(s => typeof s !== "string")) throw Error("We could not verify studio availability")
  return value
}
export function bo1AyaStudioJob(raw: unknown): BO1StudioJob {
  const value = raw as BO1StudioJob
  if (!value || !uuid.test(value.job_id) || !["queued", "processing", "completed", "failed"].includes(value.status) ||
    !["triposr-v5", "triposr-v9"].includes(value.model) || !/^[0-9a-f]{64}$/i.test(value.source_sha256) || !Number.isFinite(Date.parse(value.created_at)) ||
    (value.status === "completed" ? value.model_url !== `/api/bo1-aya/3d-studio/models/${value.job_id}.glb` : value.model_url !== null)) throw Error("We could not verify this 3D preview")
  return value
}
export const BO1_STUDIO_STAGES: Record<string, string> = { queued: "Pending", loading_model: "Preparing your 3D preview", preprocessing: "Preparing your photo", segmentation: "Preparing your item photo", inference: "Creating your 3D item", extracting_mesh: "Building your 3D item", postprocessing: "Preparing the display", exporting: "Saving your 3D preview", completed: "Your 3D preview is ready", failed: "We could not create your 3D preview" }
export type BO1StudioView = "front" | "back" | "left" | "right" | "reset"
export const BO1_STUDIO_VIEWS: Record<BO1StudioView, [number, number, number]> = { front: [0, 2.15, 5.5], back: [0, 2.15, -5.5], left: [-5.5, 2.15, 0], right: [5.5, 2.15, 0], reset: [3.8, 2.8, 5.3] }

/** Describe the selected artifact, never the current inference configuration. */
export function bo1AyaArtifactLabel(job: BO1StudioJob): string {
  const engine = job.model === "triposr-v9" ? "TripoSR V9 · V7 + V9-G" : "TripoSR V5"
  return `${engine} · ${job.provenance_verified && job.texture_strategy ? job.texture_strategy : "strategy not verified"}`
}

/** V9 export rotates around X only: the recorded +X front remains +X in GLB. */
export function bo1AyaArtifactView(view: BO1StudioView, job: BO1StudioJob | null): BO1StudioView {
  if (!job?.provenance_verified || job.front_axis !== "+X raw TSR") return view
  return ({front: "right", back: "left", left: "front", right: "back", reset: "reset"} as const)[view]
}
