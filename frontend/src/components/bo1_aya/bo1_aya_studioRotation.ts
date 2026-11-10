/** Twenty seconds per turn; this display transform never edits the loaded asset. */
export const BO1_STUDIO_ROTATION_SPEED = Math.PI / 10
export const BO1_STUDIO_INTERACTION_PAUSE_MS = 300
export type BO1StudioInteraction = { active: boolean; resumeAt: number }

export function bo1AyaRotationAngle(angle: number, delta: number, enabled: boolean, paused: boolean): number {
  if (!enabled || paused || !Number.isFinite(delta) || delta <= 0) return angle
  return (angle + BO1_STUDIO_ROTATION_SPEED * delta) % (Math.PI * 2)
}
