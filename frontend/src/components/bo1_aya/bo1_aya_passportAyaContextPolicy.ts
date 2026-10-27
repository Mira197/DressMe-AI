/**
 * bo1_aya_passportAyaContextPolicy.ts
 *
 * Rules governing the Aya × Digital Garment Passport context link (Phase 6D).
 *
 * KEY INVARIANTS
 * - UUIDs are NEVER displayed in user-facing text.
 * - The garment label is derived from human-readable attributes only.
 * - The client only sends the ID hint; the server re-validates on every turn.
 * - A stale or cleared target is detected and silently removed before sending.
 * - No garment context is ever injected from free text.
 */

import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaPassportFields, bo1AyaMaskPassportIds } from "./bo1_aya_passportPolicy"

const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** Selected garment context for the current chat turn. */
export type BO1AyaPassportAyaTarget = {
  /** Validated UUID — server will re-check ownership. */
  garmentId: string
  /** Human-readable label for display only; never the UUID. */
  label: string
}

/**
 * Build a display label from garment attributes.
 * Never includes the garment_id or any technical identifier.
 */
export function bo1AyaBuildTargetLabel(garment: BO1AyaGarment): string {
  const fields = bo1AyaPassportFields(garment)
  return fields.filter((field) => (field.key === "category" || field.key === "color") && field.state === "known")
    .map((field) => field.value).join(" · ") || "Vêtement sélectionné"
}

/**
 * Validate a raw garment ID before using it as a chat target hint.
 * Rejects blank strings, malformed UUIDs, and non-string values.
 */
export function bo1AyaValidateTargetId(id: unknown): id is string {
  return typeof id === "string" && uuidPattern.test(id)
}

/**
 * Produce a BO1AyaPassportAyaTarget from a validated garment.
 * Returns null if the garment_id is malformed (should never happen after Phase 6B).
 */
export function bo1AyaBuildPassportTarget(
  garment: BO1AyaGarment,
): BO1AyaPassportAyaTarget | null {
  const id = garment.metadata.garment_id
  if (!bo1AyaValidateTargetId(id)) return null
  return {
    garmentId: id.toLowerCase(),
    label: bo1AyaBuildTargetLabel(garment),
  }
}

/**
 * Determine whether an existing target is still coherent with the active garment list.
 *
 * Call after every wardrobe refresh. If the target's garment_id is no longer present
 * in the active list, the target is considered stale and should be cleared.
 */
export function bo1AyaIsTargetStale(
  target: BO1AyaPassportAyaTarget | null,
  activeIds: ReadonlyArray<string>,
): boolean {
  if (!target) return false
  const lowerTarget = target.garmentId.toLowerCase()
  return !activeIds.some((id) => id.toLowerCase() === lowerTarget)
}

/**
 * Human-readable indicator text for the chat input area.
 * Always describes the garment by attributes — never by UUID.
 */
export function bo1AyaTargetIndicatorText(
  target: BO1AyaPassportAyaTarget | null,
): string | null {
  if (!target) return null
  return `Contexte : ${bo1AyaMaskPassportIds(target.label)}`
}

/**
 * Return the chat placeholder text depending on whether a target is set.
 */
export function bo1AyaChatPlaceholder(
  hasPending: boolean,
  target: BO1AyaPassportAyaTarget | null,
): string {
  if (hasPending) return "Résolvez d'abord la confirmation"
  if (target) return `Posez une question sur « ${bo1AyaMaskPassportIds(target.label)} »`
  return "Posez une question à Aya sur votre dressing"
}

/** Selection changes invalidate presentation of an older turn, not its trusted confirmation. */
export function bo1AyaTargetResponseIsCurrent(
  sentTarget: string | null, currentTarget: string | null,
  sentRevision = 0, currentRevision = 0,
): boolean {
  return sentRevision === currentRevision && sentTarget?.toLowerCase() === currentTarget?.toLowerCase()
}
