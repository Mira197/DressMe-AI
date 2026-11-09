export const MAX_WARDROBE_ITEMS = 50
export const MAX_OUTFIT_ITEMS = 12
export type ConfirmedAttributes = { color?:string|null; pattern?:string|null; texture?:string|null; silhouette?:string|null; length?:string|null }
export type Assessment = {
  piece_comparisons?:{owned_image_id:string;exact_image_match:boolean;product_identity_verified:false;criteria:{criterion:string;candidate_value:string|null;owned_value:string|null;status:'same'|'different'|'unknown';source:string}[]}[];
  category_status:string; comparable_count:number; exact_image_ids:string[];
  attributes:{attribute:string; candidate_value:string|null; status:string; observation:string;source?:string;comparisons?:[string,string][]}[];
  outfit_ideas:{image_ids:string[]; categories:(string|null)[]; title:string; explanation:string; compatibility_validated:boolean;composition_status?:string;ranking_evaluated?:boolean;ranking_comparison?:string;candidate_rank?:number;candidate_count?:number;score?:number;method_reference?:string;evaluation_scope?:string;intended_occasion_label?:string;occasion_explanation?:string;occasion_admissibility?:{status:string;unknown_reasons?:string[]};observations?:string[];item_labels?:(string|null)[]}[];
  idea_count:number; outfit_guidance:string; intended_occasion?:string|null; occasion_status?:string; occasion_reason?:string|null;
  proposal_ranking_comparison?:'same_context_candidates'|'per_context_only'|null; proposal_ranking_reason?:string|null;
  selected_outfit:{image_ids:string[]; categories:(string|null)[]; self_image_present:boolean; repeated_categories:string[];missing_categories:string[]};
}
export type Comparison = {a:Analysis;b:Analysis;price_difference_a_minus_b:string|null;conclusion:string;next_action:string;winner:null;preferred_for_priority?:string|null;insights?:string[];verdict_status?:string;criteria?:Record<string,unknown>}
export type Upload = { image_id: string; image_url: string; media_type: string; sha256: string }
export type Recognition = { identity_source?:string; fine_item_label?: string|null; status: 'suggested' | 'unknown'; item_label: string | null; category: string | null; confidence: null; detected_attributes?:{status:string;values:ConfirmedAttributes;sources?:Record<string,string>} }
export type Item = { item_id: string; category: string | null; image_url: string; option: string | null }
export type PolyvoreCase = { case: number; question_id: string; split: string; blank_position: number; visible_items: Item[]; candidates: Item[] }
export type Match = { product_id: string; cosine_similarity: number; rank: number }
export type Analysis = {
  customer_summary?:{explanation:string;wardrobe:string;outfits:string};
  purchase_assessment?:Assessment;
  candidate_source?: { image_id:string; image_sha256:string; source:'manual_upload'|'product_link'; title?:string|null; category?:string|null; retailer_verified:boolean; price_source:string; category_source:string; user_confirmed:boolean };
  shopping_verdict?: 'BUY' | 'SKIP' | 'REVIEW';
  decision_rules?: string[];
  decision_criteria?: Record<string, unknown>;
  decision_explanation?: string;
  wardrobe_comparison?: {
    state: string;
    items: { product_id: string; rank: number; cosine_similarity: number; image_url: string }[];
    exact_image_match_ids: string[];
    product_identity_verified: boolean;
    interpretation: string;
  };
  shopping_summary?: { headline: string; budget: string; wardrobe: string; outfit: string; advice: string; missing_fields?: string[] };
  image_evidence?: { exact_match_image_ids: string[]; product_identity_verified: boolean };
  mode: string; decision: { recommendation: string; explanation?:string; compatibility_score: number | null; confidence: number | null };
  explanation: string; explanation_fr?: string; budget: { status: string; amount_difference: string | null; overrun: string | null; price?: string | null; price_currency?: string | null };
  redundancy: { status: string; matches?: Match[] }; compatibility: {
    status: string; score?: number | null; exploratory_status?: string; exploratory_context_similarity: number | null;
    evaluated_compatibility_status?: string; evaluated_compatibility_score?: number | null;
    method?: string; method_version?: string; evaluation_scope?:string; context_items?: { product_id: string; category: string; image_reference?: string | null }[];
    limitations?: string[]; reason?: string;
  };
  rag: { status: string }; tool_calls: { name: string; status: string; error: string | null }[]; errors: string[]; stop_reason: string | null;
  missing_information?: string[]; limitations?: string[];
  decision_source?: 'llm_agent' | 'policy_fallback' | 'unavailable';
  provider_warning?: string | null;
  agent_execution?: { requested_provider:string; execution_mode:string; decision_source:string;
    iterations:number; groq:{attempts?:number;successful_calls?:number;last_error?:string|null;model?:string} };
  llm_verdict?: { verdict: string; reasoning_summary: string; supporting_evidence: string[]; concerns: string[]; uncertainties: string[]; model_and_tool_provenance: string[] };
}
export type Fitb = { ranking: { ranking: { letter: string; cosine_similarity: number; rank: number }[]; source_answer: string; source_answer_rank: number }; interpretation: string }
export type TypeAwareStudioResult = {
  method:'trained_type_aware_ranker'; model_status:'ready'; model_version:string;
  method_reference:string; evaluation_scope:string; output_semantics:string; calibrated:false;
  context_image_ids:string[]; context_categories:(string|null)[];
  ranking:{image_id:string;category:string;score:number;rank:number;method_reference:string;evaluation_scope:string;output_semantics:string}[];
  limitations:string[];
}
export type AnalyzeRequest = {
  candidate: { image_id: string; category: string | null; confirmed_attributes?:ConfirmedAttributes; category_source?:'unknown'|'suggested'|'user_confirmed' };
  wardrobe: { image_id: string; category: string | null; confirmed_attributes?:ConfirmedAttributes; category_source?:'unknown'|'suggested'|'user_confirmed' }[] | null;
  outfit_context: { image_id: string; category: string | null }[] | null;
  price: string | null; budget: string | null; currency: string; budget_currency?:string;
  product_link?: string | null; intent?: string | null;
  intended_occasion?:'everyday'|'work'|'formal'|'weekend'|'other'|'casual'|'sport'|'experimental_streetwear'|null;
  product_confirmation?: boolean; product_title?: string | null;
  provider: "local" | "groq"; cloud_consent: boolean;
}

type ValidationIssue = { field?: string; label_fr?: string; message_fr?: string }

export class ShoppingApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number) {
    super(message)
    this.name = "ShoppingApiError"
  }
}

export function apiErrorMessage(code:string, status:number, issues:ValidationIssue[]=[]):string {
 const messages:Record<string,string>={
  "link_address_not_allowed":"Use a public HTTPS product or image link. Private addresses and sign-in links are not supported.",
  "link_tls_invalid":"A secure connection to this site could not be verified. Check your computer’s date and certificate settings, or upload the photo instead.",
  "link_not_found":"This product page no longer exists. Copy a current product link or upload the photo.",
  "link_site_blocked":"This shop blocks automatic imports. Upload the product photo instead.",
  "link_no_product_image":"No product photo could be found on this page. Try the exact product page or upload its photo.",
  "link_product_ambiguous":"This page contains several products. Open a single product and copy its link.",
  "link_timeout":"The shop took too long to respond. Try again or upload the photo.",
  "link_import_failed":"This link could not be opened. Check the link or upload the product photo.",
  "link_content_unsupported":"This page cannot be imported. Use a product page or a JPG, PNG or WEBP image link.",
  "link_content_too_large":"The linked page or image is too large. Upload a photo smaller than 8 MB.",
  "link_redirect_limit":"This link redirects too many times. Copy the final product page address instead.",
  "groq_iteration_limit": "Online advice did not reach a conclusion in time. The local snapshot is still available.",
  "groq_final_verdict_missing_or_invalid": "Online advice could not provide a usable conclusion. The local snapshot is still available.",
  "comparison_category_mismatch": "Choose two pieces in the same category to compare.",
  "comparison_currency_mismatch": "Use the same currency for both pieces. No currency conversion is applied.",
  "comparison_style_mismatch": "These pieces have different detected styles. Choose a closer alternative to compare.",
  "product_link_unconfirmed": "Confirm that this photo and price belong to the linked product. The retailer has not been verified.",
  "groq_server_disabled": "Online advice is switched off. You can still use the local analysis.",
  "groq_consent_required": "Enable personalised online advice to allow a summary of your shopping details to be sent.",
  "groq_call_not_enabled_or_consented": "Online advice needs your consent and must also be enabled on the server.",
  "groq_configuration_unavailable": "Online advice is not configured correctly. Your local analysis is still available.",
  "missing_groq_api_key": "Online advice credentials are missing on the server. Your local analysis is still available.",
  "missing_groq_model": "The online advice model is not configured on the server.",
  "invalid_groq_configuration": "The online advice configuration is invalid. The server operator needs to review it.",
  "groq_client_initialization_failed": "The online advice connection could not be prepared.",
  "private_env_must_be_untracked_and_git_ignored": "Online advice is unavailable because its server configuration is not safely protected.",
  "invalid_api_key": "The online service rejected its server credentials.",
  "permission_denied": "The online service account does not have permission for this request.",
  "unknown_model_or_endpoint": "The configured online model is unavailable for this account.",
  "rate_limit_or_quota": "The online service has reached its usage limit. Try again later or use local analysis.",
  "provider_timeout": "Online advice took too long. Your photos and details are preserved; you can retry.",
  "provider_unavailable": "Online advice is temporarily unavailable. Local analysis is still available.",
  "provider_connection_error": "We couldn’t connect to online advice. Check your connection or use local analysis.",
  "provider_adapter_error": "Online advice could not process this request. Your local analysis is still available.",
  "invalid_model_or_tool_request": "The online service rejected this request. No online conclusion was produced.",
  "invalid_tool_call_schema": "The online response could not be processed. No online conclusion was used.",
  "unsupported_message_type": "Online advice could not process this request. Local analysis is still available.",
  "unknown_or_expired_image": "This photo is no longer available. Choose it again to continue.",
  "upload_size_limit": "Choose a photo smaller than 8 MB.",
  "invalid_image_bytes": "This file could not be opened as an image.",
  "unsupported_image_format": "Choose a JPG, PNG or WEBP photo.",
  "image_content_type_mismatch": "The file contents don’t match its image type.",
  "validation_error": "Check your photos, categories and amounts before continuing.",
  "local_clip_fitb_unavailable": "The comparison is unavailable. No result has been invented.",
  "trained_compatibility_unavailable": "Outfit comparison is unavailable on this server. Your selections are preserved.",
  "trained_ranker_inference_unavailable": "We couldn’t calculate this comparison. Your selections are preserved; you can retry.",
  "invalid_ranking_context": "A photo is repeated in the look or also used as an alternative. Choose distinct photos.",
  "local_category_detection_unavailable": "We couldn’t identify the category. You can choose it manually.",
  "origin_not_allowed": "This page is not authorised to connect to the shopping service."
}
 const normalizedCode=code.replace(/^model:/,"")
 if(normalizedCode==="validation_error"&&issues.length){
  const labels:Record<string,string>={wardrobe:"Wardrobe",candidate:"Your piece",outfit_context:"Your look",image_id:"Photo",category:"Category",price:"Price",budget:"Budget",currency:"Currency"}
  const fields=[...new Set(issues.map(issue=>labels[(issue.field||"").split(".")[0]]||"Shopping details"))]
  return `Please check: ${fields.join(", ")}. Your photos and details are preserved.`
 }
 return messages[normalizedCode]||"We couldn’t complete this analysis. Your photos and details are preserved; please try again."
}

const env = (import.meta as ImportMeta & { env: Record<string, string | undefined> }).env
const base = (env.VITE_BO4_FARAH_API_URL || "http://127.0.0.1:8764").replace(/\/$/, "")
export const imageUrl = (path: string) => `${base}${path}`

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 240_000)
  try {
    const response = await fetch(`${base}/bo4${path}`, { ...init, signal: controller.signal })
    let data = null
    try { data = response.status === 204 ? null : await response.json() } catch { throw new Error("The server response could not be read. Your photos and details are preserved.") }
    if (!response.ok) {
      if (response.status === 404 && path === "/studio/type-aware") {
        throw new ShoppingApiError("The outfit studio is unavailable on this server. Restart the shopping service and reload the page.", "studio_route_unavailable", 404)
      }
      const detail = typeof data?.detail === "string" ? data.detail : typeof data?.detail?.code === "string" ? data.detail.code : ""
      const issues = Array.isArray(data?.errors) ? data.errors as ValidationIssue[] : []
      const safeCode = /^(model:)?[a-z_]{1,80}$/.test(detail) ? detail : "api_error"
      throw new ShoppingApiError(apiErrorMessage(safeCode, response.status, issues), safeCode, response.status)
    }
    return data as T
  } catch (error) {
    if (error instanceof TypeError) throw new ShoppingApiError("The shopping service is unreachable. Your photos and amounts are preserved; please try again.", "api_unreachable", 0)
    if (error instanceof DOMException && error.name === "AbortError") throw new ShoppingApiError("This is taking longer than expected. Your details are preserved; a previous analysis may still finish.", "api_timeout", 0)
    throw error
  } finally { window.clearTimeout(timer) }
}

export function validateFile(file: File) {
  if (!["image/jpeg", "image/png", "image/webp", "image/jfif", "image/pjpeg"].includes(file.type) && !(file.type === "" && /\.jfif$/i.test(file.name))) throw new Error("Choose a JPG, PNG or WEBP photo.")
  if (!file.size || file.size > 8 * 1024 * 1024) throw new Error("Choose a non-empty photo smaller than 8 MB.")
}
export async function uploadImage(file: File) {
  validateFile(file)
  // MIME is derived from magic bytes; the server still decodes and validates fully.
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer())
  const jpeg = header[0] === 255 && header[1] === 216 && header[2] === 255
  const mime = jpeg ? "image/jpeg" : file.type
  const result = await call<Upload>("/images", { method: "POST", headers: { "Content-Type": mime }, body: file })
  if (!result?.image_id || !result.image_url) throw new Error("The photo upload did not complete. Please try again.")
  return result
}
// Recover an expired capability only from the exact image still held locally.
// Never retry an analysis/cloud request or bypass an integrity failure.
export async function ensureImageUpload(file:File, upload?:Upload|null):Promise<Upload> {
  if (!upload) return uploadImage(file)
  const controller=new AbortController()
  const timer=window.setTimeout(()=>controller.abort(),30000)
  try {
    const response=await fetch(`${base}/bo4/images/${encodeURIComponent(upload.image_id)}`,{signal:controller.signal,cache:'no-store'})
    await response.body?.cancel()
    if(response.ok)return upload
    if(response.status===404)return uploadImage(file)
    throw new ShoppingApiError(apiErrorMessage(response.status===409?'image_integrity_error':'api_error',response.status),'image_validation_failed',response.status)
  } catch(error) {
    if(error instanceof TypeError)throw new ShoppingApiError("The photo service is unreachable. Your photos are preserved.",'api_unreachable',0)
    throw error
  } finally {window.clearTimeout(timer)}
}
export const removeImage = (id: string) => call<void>(`/images/${encodeURIComponent(id)}`, { method: "DELETE" })
export async function importProductLink(url:string) {
  const result=await call<{upload:Upload;title:string|null;price:string|null;currency:string|null;category?:string|null;metadata_source:string;source_url:string;retailer_verified:false}>("/product-link",{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})})
  if(!result?.upload?.image_id || !result.upload.image_url?.startsWith('/bo4/images/'))throw new Error("The imported photo could not be verified.")
  const photo=await fetch(imageUrl(result.upload.image_url),{cache:'no-store'})
  if(!photo.ok)throw new Error("The imported photo is unavailable. Please try again.")
  const file=new File([await photo.blob()],"bo4_farah_linked_product",{type:result.upload.media_type})
  validateFile(file)
  return {...result,file}
}
export async function identifyImage(id: string) {
  const result = await call<Recognition>(`/images/${encodeURIComponent(id)}/identify`, { method: "POST" })
  if (!result || !['suggested', 'unknown'].includes(result.status) ||
      (result.category !== null && !['tops','bottoms','dresses','outerwear','footwear','bags','accessories'].includes(result.category)) ||
      (result.item_label !== null && typeof result.item_label !== 'string')) throw new Error("We couldn’t identify this piece. You can choose its category.")
  return result
}
export async function checkGroqAvailability() {
  const health = await call<{ groq_api_enabled: boolean }>("/health")
  if (typeof health?.groq_api_enabled !== "boolean") throw new Error("Online advice status is unknown. No online request was sent.")
  if (!health.groq_api_enabled) throw new Error(apiErrorMessage("groq_server_disabled", 403))
}
export async function analyze(body: AnalyzeRequest) {
  if (body.provider === "groq" && body.cloud_consent !== true) throw new Error(apiErrorMessage("groq_consent_required", 403))
  const result = await call<Analysis>("/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
  if (!result?.decision || !["buy", "skip", "insufficient_information", "consider"].includes(result.decision.recommendation) ||
      typeof result.explanation !== "string" || typeof result.budget?.status !== "string" ||
      typeof result.redundancy?.status !== "string" || typeof result.compatibility?.status !== "string" ||
      (result.compatibility.exploratory_context_similarity !== undefined &&
       result.compatibility.exploratory_context_similarity !== null &&
       !Number.isFinite(result.compatibility.exploratory_context_similarity)) ||
      typeof result.rag?.status !== "string" || !Array.isArray(result.tool_calls) ||
      (result.redundancy.matches !== undefined && !Array.isArray(result.redundancy.matches))) throw new Error("The analysis response is incomplete. No result has been displayed.")
  return result
}
export async function getCases() {
  const result = await call<PolyvoreCase[]>("/polyvore/cases")
  if (!Array.isArray(result) || !result.every(c => Array.isArray(c.visible_items) && Array.isArray(c.candidates) && c.candidates.length === 4)) throw new Error("Cas Polyvore incomplets.")
  return result
}
export async function analyzeCase(number: number) {
  const result = await call<Fitb>(`/polyvore/cases/${number}/fitb`, { method: "POST" })
  if (!Array.isArray(result?.ranking?.ranking) || result.ranking.ranking.length !== 4 || !result.ranking.ranking.every(r =>
      Number.isFinite(r.cosine_similarity) && r.cosine_similarity >= -1 && r.cosine_similarity <= 1)) throw new Error("Classement FITB incomplet.")
  return result
}
export async function rankTypeAwareStudio(context:AnalyzeRequest['outfit_context'], candidates:AnalyzeRequest['wardrobe']):Promise<TypeAwareStudioResult> {
  if (!context?.length || context.length>MAX_OUTFIT_ITEMS) throw new Error("Choose between 1 and 12 pieces for your look.")
  if (!candidates || candidates.length!==4) throw new Error("Choose exactly four alternatives.")
  if (new Set(context.map(item=>item.image_id)).size!==context.length ||
      new Set(candidates.map(item=>item.image_id)).size!==candidates.length ||
      context.some(item=>candidates.some(candidate=>candidate.image_id===item.image_id)) ||
      context.some(item=>!item.category) || candidates.some(item=>!item.category)) {
    throw new Error("Use distinct photos and select a category for every piece.")
  }
  const result=await call<TypeAwareStudioResult>("/studio/type-aware",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({context,candidates})})
  if (result?.method!=="trained_type_aware_ranker" || result.model_status!=="ready" ||
      result.ranking?.length!==4 || result.calibrated!==false ||
      !result.ranking.every(row=>Number.isFinite(row.score) && row.method_reference===result.method_reference)) {
    throw new Error("The outfit comparison response is incomplete or could not be verified.")
  }
  return result
}
export const getTools = () => call<Record<string, string>>("/tools")

export const comparePurchases = (a:AnalyzeRequest,b:AnalyzeRequest,priority:string) => call<Comparison>("/compare", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({a,b,priority})})

export type OutfitEvaluation = {
  candidate_image_id:string; context_image_ids:string[]; method:'trained'|'not_evaluated';
  compatibility:{status:string;score:number|null;method_reference?:string;evaluation_scope?:string;reasons?:string[]};
  global_compatibility_status:'not_evaluated';occasion:{requested:string|null;status:string};interpretation_fr:string;
}
export async function evaluateOutfit(request:AnalyzeRequest, ids:string[]):Promise<OutfitEvaluation> {
  if (!ids.length || new Set(ids).size!==ids.length || ids.includes(request.candidate.image_id)) throw new Error("Choose distinct wardrobe pieces without repeating your new piece.")
  const context=ids.map(id=>request.wardrobe?.find(item=>item.image_id===id))
  if (context.some(item=>!item)) throw new Error("A piece in this look is no longer in your wardrobe. Run the analysis again.")
  const result=await call<OutfitEvaluation>("/outfits/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({...request,outfit_context:context,provider:'local',cloud_consent:false})})
  if (result.candidate_image_id!==request.candidate.image_id || JSON.stringify(result.context_image_ids)!==JSON.stringify(ids)) throw new Error("The result does not match your selected look.")
  return result
}
