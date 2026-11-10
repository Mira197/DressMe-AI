/**
 * BO2 Personalized AI Stylist — Virtual Try-On Modal Component.
 *
 * Implements:
 * - Real recommendation garment consumption (upper_body, lower_body, full_outfit)
 * - Photo upload with validation (JPEG/PNG/WebP, <= 10MB)
 * - Safe Sample Model selection (converts sample image into File blob)
 * - Privacy notice & explicit user consent gate
 * - State machine: idle -> ready -> generating -> success / partial_success / error
 * - Cancellation support via AbortController
 * - High-resolution result preview & direct image download
 * - Mock mode simulation labeling
 * - Automatic object URL cleanup (zero memory leaks, zero localStorage photo persistence)
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  Check,
  CircleUserRound,
  Download,
  Info,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { photos } from './data'
import type { OutfitItemBO2, GarmentItemBO2 } from './stylist_types_bo2'
import {
  checkVTOHealth_bo2,
  executeVTOTryOn_bo2,
  VTOApiError_bo2,
  type VTOGarmentPayloadBO2,
  type VTOModeBO2,
  type VTOTryOnResponseBO2,
} from './stylist_vto_api_bo2'

export interface TryOnItemBO2 {
  name: string
  image: string
  details?: string
  outfit?: OutfitItemBO2
  garments?: GarmentItemBO2[]
  mode?: VTOModeBO2
}

interface TryOnModalProps {
  item: TryOnItemBO2
  onClose: () => void
  onSave: () => void
  notify: (text: string) => void
}

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024 // 10 MB
const ALLOWED_MIME_TYPES = ['image/jpeg', 'image/png', 'image/webp']

// Categorization helper mapping recommendation categories to Leffa domains
function categorizeGarment(categoryRaw?: string): 'upper_body' | 'lower_body' | 'unsupported' {
  const cat = (categoryRaw || '').toLowerCase().trim()
  if (
    cat.includes('top') ||
    cat.includes('shirt') ||
    cat.includes('sweater') ||
    cat.includes('hoodie') ||
    cat.includes('blouse') ||
    cat.includes('jacket') ||
    cat.includes('blazer') ||
    cat.includes('cardigan') ||
    cat.includes('pullover') ||
    cat.includes('vest')
  ) {
    return 'upper_body'
  }
  if (
    cat.includes('bottom') ||
    cat.includes('pant') ||
    cat.includes('jean') ||
    cat.includes('trouser') ||
    cat.includes('skirt') ||
    cat.includes('short') ||
    cat.includes('chino') ||
    cat.includes('legging')
  ) {
    return 'lower_body'
  }
  return 'unsupported'
}

export function TryOnModal_bo2({ item, onClose, onSave, notify }: TryOnModalProps) {
  // Photo & Preview State
  const [photoFile, setPhotoFile] = useState<File | null>(null)
  const [photoPreviewUrl, setPhotoPreviewUrl] = useState<string>('')
  const [isSampleModel, setIsSampleModel] = useState<boolean>(false)

  // Consent & Mode State
  const [consentGiven, setConsentGiven] = useState<boolean>(false)
  const [selectedMode, setSelectedMode] = useState<VTOModeBO2>('full_outfit')

  // Execution & Diagnostics State
  const [status, setStatus] = useState<'idle' | 'generating' | 'success' | 'partial_success' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState<string>('')
  const [resultData, setResultData] = useState<VTOTryOnResponseBO2 | null>(null)
  const [healthStatus, setHealthStatus] = useState<{ checked: boolean; mockMode: boolean }>({
    checked: false,
    mockMode: true,
  })

  // Abort Controller for request cancellation
  const abortControllerRef = useRef<AbortController | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Clean up object URLs on unmount or file change
  useEffect(() => {
    return () => {
      if (photoPreviewUrl && photoPreviewUrl.startsWith('blob:')) {
        URL.revokeObjectURL(photoPreviewUrl)
      }
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
    }
  }, [photoPreviewUrl])

  // Initial health check to discover mock mode
  useEffect(() => {
    let active = true
    checkVTOHealth_bo2()
      .then((health) => {
        if (active) {
          setHealthStatus({ checked: true, mockMode: health.mock_mode })
        }
      })
      .catch(() => {
        if (active) {
          setHealthStatus({ checked: true, mockMode: true })
        }
      })
    return () => {
      active = false
    }
  }, [])

  // Analyze available garments from the recommendation
  const { upperGarment, lowerGarment, unsupportedGarments, availableModes } = useMemo(() => {
    const rawGarments: GarmentItemBO2[] =
      item.garments && item.garments.length > 0
        ? item.garments
        : item.outfit?.garments && item.outfit.garments.length > 0
        ? item.outfit.garments
        : []

    // If no garments array, try to infer from single item
    let upper: GarmentItemBO2 | null = null
    let lower: GarmentItemBO2 | null = null
    const unsupported: GarmentItemBO2[] = []

    if (rawGarments.length === 0 && item.image) {
      // Single fallback item
      upper = {
        name: item.name,
        category: 'Tops',
        image_url: item.image,
      }
    } else {
      for (const g of rawGarments) {
        const cat = categorizeGarment(g.category)
        if (cat === 'upper_body' && !upper && g.image_url) {
          upper = g
        } else if (cat === 'lower_body' && !lower && g.image_url) {
          lower = g
        } else {
          unsupported.push(g)
        }
      }
    }

    const modes: VTOModeBO2[] = []
    if (upper && lower) {
      modes.push('full_outfit', 'upper_body', 'lower_body')
    } else if (upper) {
      modes.push('upper_body')
    } else if (lower) {
      modes.push('lower_body')
    }

    return {
      upperGarment: upper,
      lowerGarment: lower,
      unsupportedGarments: unsupported,
      availableModes: modes,
    }
  }, [item])

  // Sync selectedMode with available modes
  useEffect(() => {
    if (availableModes.length > 0 && !availableModes.includes(selectedMode)) {
      setSelectedMode(availableModes[0])
    }
  }, [availableModes, selectedMode])

  // Escape key handler for accessible modal closing
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && status !== 'generating') {
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, status])

  // Handle Photo File Selection with Validation
  const handlePhotoSelect = (file: File) => {
    setErrorMessage('')

    if (!ALLOWED_MIME_TYPES.includes(file.type)) {
      setErrorMessage('Please select a valid image file (JPEG, PNG, or WebP).')
      return
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setErrorMessage(
        `File is too large (${(file.size / (1024 * 1024)).toFixed(1)} MB). Maximum allowed size is 10 MB.`
      )
      return
    }

    if (photoPreviewUrl && photoPreviewUrl.startsWith('blob:')) {
      URL.revokeObjectURL(photoPreviewUrl)
    }

    const previewUrl = URL.createObjectURL(file)
    setPhotoFile(file)
    setPhotoPreviewUrl(previewUrl)
    setIsSampleModel(false)
    setStatus('idle')
    setResultData(null)
  }

  // Handle Sample Model Selection
  const handleUseSampleModel = async () => {
    setErrorMessage('')
    try {
      // Fetch sample portrait and convert to a real File blob
      const res = await fetch(photos.discover)
      const blob = await res.blob()
      const sampleFile = new File([blob], 'sample_model_discover.jpg', {
        type: blob.type || 'image/jpeg',
      })

      if (photoPreviewUrl && photoPreviewUrl.startsWith('blob:')) {
        URL.revokeObjectURL(photoPreviewUrl)
      }

      const previewUrl = URL.createObjectURL(sampleFile)
      setPhotoFile(sampleFile)
      setPhotoPreviewUrl(previewUrl)
      setIsSampleModel(true)
      setStatus('idle')
      setResultData(null)
    } catch {
      // Offline fallback: Use sample URL directly for preview and note
      setPhotoPreviewUrl(photos.discover)
      setIsSampleModel(true)
      setErrorMessage(
        'Could not load sample model image blob. Please upload a personal photo to proceed.'
      )
    }
  }

  // Reset photo selection
  const handleClearPhoto = () => {
    if (photoPreviewUrl && photoPreviewUrl.startsWith('blob:')) {
      URL.revokeObjectURL(photoPreviewUrl)
    }
    setPhotoFile(null)
    setPhotoPreviewUrl('')
    setIsSampleModel(false)
    setStatus('idle')
    setResultData(null)
    setErrorMessage('')
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  // Cancel in-flight generation
  const handleCancelGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }
    setStatus('idle')
    setErrorMessage('Try-on generation was canceled.')
  }

  // Execute Virtual Try-On
  const handleGenerateTryOn = async () => {
    if (!photoFile) {
      setErrorMessage('Please select or upload a person photo first.')
      return
    }

    if (!consentGiven) {
      setErrorMessage('Please check the consent box to proceed with Virtual Try-On.')
      return
    }

    // Prepare garments payload for backend
    const garmentsPayload: VTOGarmentPayloadBO2[] = []

    if (selectedMode === 'full_outfit') {
      if (upperGarment && upperGarment.image_url) {
        garmentsPayload.push({
          category: upperGarment.category,
          name: upperGarment.name,
          image_url: upperGarment.image_url,
        })
      }
      if (lowerGarment && lowerGarment.image_url) {
        garmentsPayload.push({
          category: lowerGarment.category,
          name: lowerGarment.name,
          image_url: lowerGarment.image_url,
        })
      }
    } else if (selectedMode === 'upper_body' && upperGarment && upperGarment.image_url) {
      garmentsPayload.push({
        category: upperGarment.category,
        name: upperGarment.name,
        image_url: upperGarment.image_url,
      })
    } else if (selectedMode === 'lower_body' && lowerGarment && lowerGarment.image_url) {
      garmentsPayload.push({
        category: lowerGarment.category,
        name: lowerGarment.name,
        image_url: lowerGarment.image_url,
      })
    }

    if (garmentsPayload.length === 0) {
      setErrorMessage('No valid garment images found for the selected try-on mode.')
      return
    }

    setStatus('generating')
    setErrorMessage('')
    setResultData(null)

    const controller = new AbortController()
    abortControllerRef.current = controller

    try {
      const response = await executeVTOTryOn_bo2(
        {
          photo: photoFile,
          mode: selectedMode,
          garments: garmentsPayload,
        },
        controller.signal
      )

      setResultData(response)
      if (response.status === 'SUCCESS') {
        setStatus('success')
        notify(
          response.is_mock
            ? 'Virtual Try-On preview generated (Mock Mode)'
            : 'Virtual Try-On generated successfully'
        )
      } else if (response.status === 'PARTIAL_SUCCESS') {
        setStatus('partial_success')
        notify('Partial try-on generated: Upper body completed, lower body failed.')
      }
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        // User canceled, already handled in handleCancelGeneration
        return
      }
      setStatus('error')
      if (err instanceof VTOApiError_bo2) {
        setErrorMessage(err.message)
      } else {
        setErrorMessage(
          'An unexpected error occurred during Virtual Try-On. Please try again.'
        )
      }
    } finally {
      abortControllerRef.current = null
    }
  }

  // Download Generated Result
  const handleDownloadResult = () => {
    if (!resultData?.result_image) return
    const link = document.createElement('a')
    link.href = resultData.result_image
    link.download = `dressme-vto-${selectedMode}-${Date.now()}.png`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    notify('Try-on image downloaded')
  }

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="modal modal-wide"
        role="dialog"
        aria-modal="true"
        aria-label="Virtual Try-On"
        onMouseDown={(e) => e.stopPropagation()}
        style={{ maxWidth: '960px' }}
      >
        {/* Modal Header */}
        <div className="modal-head">
          <div>
            <span className="eyebrow" style={{ color: 'var(--burgundy)', letterSpacing: '0.08em' }}>
              DressMe AI Studio
            </span>
            <h2 style={{ margin: '2px 0 0', fontSize: '1.45rem' }}>Virtual Try-On</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            aria-label="Close dialog"
            onClick={status === 'generating' ? handleCancelGeneration : onClose}
          >
            <X size={20} />
          </button>
        </div>

        {/* Modal Body */}
        <div className="tryon-layout" style={{ gap: '24px', marginTop: '8px' }}>
          {/* Left Column: Garment Information & Try-on Mode Selector */}
          <section
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: '14px',
              borderRight: '1px solid var(--border)',
              paddingRight: '18px',
            }}
          >
            <div>
              <span className="eyebrow" style={{ fontSize: '0.72rem' }}>
                Selected Recommendation
              </span>
              <h3 style={{ margin: '4px 0 2px', fontSize: '1.15rem' }}>{item.name}</h3>
              <p style={{ margin: 0, fontSize: '0.8rem', color: 'var(--taupe)' }}>
                {item.details || 'Grounded pieces from your personalized DressMe edit'}
              </p>
            </div>

            {/* Mode Selector Tabs (if multiple modes available) */}
            {availableModes.length > 1 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--taupe)' }}>
                  Try-On Mode:
                </span>
                <div
                  style={{
                    display: 'flex',
                    gap: '4px',
                    background: 'var(--surface)',
                    padding: '3px',
                    borderRadius: '8px',
                    border: '1px solid var(--border)',
                  }}
                >
                  {availableModes.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => {
                        setSelectedMode(m)
                        setStatus('idle')
                        setResultData(null)
                      }}
                      style={{
                        flex: 1,
                        padding: '6px 8px',
                        border: 'none',
                        borderRadius: '6px',
                        fontSize: '0.75rem',
                        fontWeight: selectedMode === m ? 600 : 500,
                        background: selectedMode === m ? 'var(--burgundy)' : 'transparent',
                        color: selectedMode === m ? '#ffffff' : 'var(--wine)',
                        cursor: 'pointer',
                        transition: 'all 0.15s ease',
                      }}
                    >
                      {m === 'full_outfit'
                        ? 'Full Look'
                        : m === 'upper_body'
                        ? 'Top Only'
                        : 'Bottom Only'}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Included Garments Cards */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--taupe)' }}>
                Pieces for Try-On:
              </span>

              {/* Upper-body Item */}
              {(selectedMode === 'full_outfit' || selectedMode === 'upper_body') && upperGarment && (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '8px 10px',
                    borderRadius: '10px',
                    border: '1px solid var(--border)',
                    background: 'var(--surface)',
                  }}
                >
                  <img
                    src={upperGarment.image_url}
                    alt={upperGarment.name}
                    style={{
                      width: '46px',
                      height: '58px',
                      borderRadius: '6px',
                      objectFit: 'cover',
                      border: '1px solid var(--border)',
                    }}
                  />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span
                        style={{
                          background: 'var(--blush)',
                          color: 'var(--burgundy)',
                          fontSize: '0.65rem',
                          fontWeight: 700,
                          padding: '2px 6px',
                          borderRadius: '4px',
                        }}
                      >
                        TOP
                      </span>
                      {upperGarment.color && (
                        <span style={{ fontSize: '0.7rem', color: 'var(--taupe)' }}>
                          {upperGarment.color}
                        </span>
                      )}
                    </div>
                    <p
                      style={{
                        margin: '2px 0 0',
                        fontSize: '0.82rem',
                        fontWeight: 600,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {upperGarment.name}
                    </p>
                  </div>
                </div>
              )}

              {/* Lower-body Item */}
              {(selectedMode === 'full_outfit' || selectedMode === 'lower_body') && lowerGarment && (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '8px 10px',
                    borderRadius: '10px',
                    border: '1px solid var(--border)',
                    background: 'var(--surface)',
                  }}
                >
                  <img
                    src={lowerGarment.image_url}
                    alt={lowerGarment.name}
                    style={{
                      width: '46px',
                      height: '58px',
                      borderRadius: '6px',
                      objectFit: 'cover',
                      border: '1px solid var(--border)',
                    }}
                  />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span
                        style={{
                          background: 'var(--blush)',
                          color: 'var(--burgundy)',
                          fontSize: '0.65rem',
                          fontWeight: 700,
                          padding: '2px 6px',
                          borderRadius: '4px',
                        }}
                      >
                        BOTTOM
                      </span>
                      {lowerGarment.color && (
                        <span style={{ fontSize: '0.7rem', color: 'var(--taupe)' }}>
                          {lowerGarment.color}
                        </span>
                      )}
                    </div>
                    <p
                      style={{
                        margin: '2px 0 0',
                        fontSize: '0.82rem',
                        fontWeight: 600,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {lowerGarment.name}
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Unsupported Items Informational Note */}
            {unsupportedGarments.length > 0 && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '6px',
                  padding: '8px 10px',
                  borderRadius: '8px',
                  background: '#f9f8f6',
                  fontSize: '0.72rem',
                  color: 'var(--taupe)',
                  lineHeight: '1.3',
                }}
              >
                <Info size={14} style={{ flexShrink: 0, marginTop: '2px' }} />
                <span>
                  <b>Excluded from VTO:</b>{' '}
                  {unsupportedGarments.map((g) => `${g.name} (${g.category})`).join(', ')}.
                  Footwear and accessories are not processed by the garment generation model.
                </span>
              </div>
            )}

            {/* Model Architecture Note */}
            <div style={{ marginTop: 'auto', paddingTop: '10px' }}>
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  fontSize: '0.7rem',
                  color: 'var(--taupe)',
                }}
              >
                <Sparkles size={12} color="var(--burgundy)" />
                Powered by AI
              </span>
            </div>
          </section>

          {/* Right Column: Photo Upload, Preview, Execution & Result */}
          <section className="tryon-preview" style={{ display: 'flex', flexDirection: 'column' }}>
            {/* Simulation Badge */}
            <span
              className="demo-label"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                background: healthStatus.mockMode ? '#eef2ff' : 'var(--blush)',
                color: healthStatus.mockMode ? '#3730a3' : 'var(--burgundy)',
                fontWeight: 600,
              }}
            >
              <Sparkles size={11} />
              {healthStatus.mockMode ? 'Simulated Preview (Mock Mode)' : 'AI Virtual Try-On'}
            </span>

            {/* Display Area: Generated Result vs Photo Preview vs Empty Placeholder */}
            <div
              style={{
                width: '100%',
                height: '355px',
                borderRadius: '14px',
                overflow: 'hidden',
                position: 'relative',
                background: '#f8f8f9',
                border: '1px solid var(--border)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              {status === 'generating' ? (
                /* Loading State */
                <div
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: '12px',
                    padding: '24px',
                    textAlign: 'center',
                  }}
                >
                  <Loader2 className="animate-spin" size={38} color="var(--burgundy)" />
                  <div>
                    <h4 style={{ margin: 0, fontSize: '1rem', color: 'var(--wine)' }}>
                      {healthStatus.mockMode
                        ? 'Simulating Virtual Try-On...'
                        : 'Creating your look (20–45s)...'}
                    </h4>
                    <p style={{ margin: '4px 0 0', fontSize: '0.78rem', color: 'var(--taupe)' }}>
                      {selectedMode === 'full_outfit'
                        ? 'Applying top (VITON-HD) followed by bottom (DressCode)...'
                        : `Applying ${selectedMode.replace('_', ' ')} garment...`}
                    </p>
                    {!healthStatus.mockMode && (
                      <p style={{ margin: '6px 0 0', fontSize: '0.72rem', color: 'var(--taupe)', fontStyle: 'italic' }}>
                        Note: Closing this window may not stop an already-running remote ZeroGPU job.
                      </p>
                    )}
                  </div>
                </div>
              ) : resultData?.result_image ? (
                /* Result Preview */
                <div style={{ width: '100%', height: '100%', position: 'relative' }}>
                  <img
                    src={resultData.result_image}
                    alt="Virtual Try-On Result"
                    style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                  />
                  <div
                    style={{
                      position: 'absolute',
                      right: '10px',
                      bottom: '10px',
                      borderRadius: '8px',
                      background: 'rgba(255, 255, 255, 0.92)',
                      padding: '5px 10px',
                      fontSize: '0.7rem',
                      fontWeight: 600,
                      color: 'var(--burgundy)',
                      boxShadow: '0 2px 6px rgba(0,0,0,0.1)',
                    }}
                  >
                    {resultData.duration_seconds.toFixed(2)}s · {resultData.mode.replace('_', ' ')} · {resultData.is_mock ? 'Simulated' : 'Real'}
                  </div>
                </div>
              ) : photoPreviewUrl ? (
                /* Selected Photo Preview */
                <div style={{ width: '100%', height: '100%', position: 'relative' }}>
                  <img
                    src={photoPreviewUrl}
                    alt="User photo preview"
                    style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                  />
                  {isSampleModel && (
                    <span
                      style={{
                        position: 'absolute',
                        left: '10px',
                        bottom: '10px',
                        background: 'rgba(0,0,0,0.65)',
                        color: '#fff',
                        padding: '4px 8px',
                        borderRadius: '6px',
                        fontSize: '0.7rem',
                      }}
                    >
                      Sample Model
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={handleClearPhoto}
                    style={{
                      position: 'absolute',
                      top: '10px',
                      right: '10px',
                      background: 'rgba(255, 255, 255, 0.85)',
                      border: 'none',
                      borderRadius: '50%',
                      width: '28px',
                      height: '28px',
                      display: 'grid',
                      placeItems: 'center',
                      cursor: 'pointer',
                    }}
                    title="Remove photo"
                  >
                    <Trash2 size={14} color="var(--wine)" />
                  </button>
                </div>
              ) : (
                /* Empty Placeholder */
                <div className="model-placeholder" style={{ padding: '24px' }}>
                  <CircleUserRound style={{ width: '56px', height: '56px', color: 'var(--rose)' }} />
                  <p style={{ margin: '8px 0 0', fontSize: '0.85rem', color: 'var(--taupe)' }}>
                    Upload your full-body or upper-body photo, or use our sample model.
                  </p>
                </div>
              )}
            </div>

            {/* Error or Partial Success Banner */}
            {errorMessage && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  marginTop: '10px',
                  padding: '8px 12px',
                  borderRadius: '8px',
                  background: '#fef2f2',
                  border: '1px solid #fecaca',
                  color: '#991b1b',
                  fontSize: '0.78rem',
                }}
              >
                <AlertCircle size={15} style={{ flexShrink: 0 }} />
                <span>{errorMessage}</span>
              </div>
            )}

            {status === 'partial_success' && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  marginTop: '10px',
                  padding: '8px 12px',
                  borderRadius: '8px',
                  background: '#fffbeb',
                  border: '1px solid #fde68a',
                  color: '#92400e',
                  fontSize: '0.78rem',
                }}
              >
                <AlertCircle size={15} style={{ flexShrink: 0 }} />
                <span>
                  <b>Partial Try-On:</b> Stage 1 (Top) completed, but Stage 2 (Bottom) failed. Displaying upper-body try-on.
                </span>
              </div>
            )}

            {/* Action Bar 1: Photo selection triggers */}
            <div className="two-actions" style={{ marginTop: '10px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <label className="upload-btn" style={{ margin: 0, textAlign: 'center', cursor: 'pointer' }}>
                <Upload size={14} /> Upload Your Photo
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) handlePhotoSelect(f)
                  }}
                  disabled={status === 'generating'}
                />
              </label>

              <button
                type="button"
                className="btn btn-outline"
                onClick={handleUseSampleModel}
                disabled={status === 'generating'}
                style={{ fontSize: '0.8rem', padding: '8px 12px' }}
              >
                Use Sample Model
              </button>
            </div>

            {/* Privacy & Consent Gate */}
            <div style={{ margin: '10px 0 4px', display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
              <input
                id="vto-consent-checkbox"
                type="checkbox"
                checked={consentGiven}
                onChange={(e) => setConsentGiven(e.target.checked)}
                style={{ marginTop: '2px', cursor: 'pointer', accentColor: 'var(--burgundy)' }}
              />
              <label
                htmlFor="vto-consent-checkbox"
                style={{ fontSize: '0.72rem', color: 'var(--taupe)', cursor: 'pointer', lineHeight: '1.3' }}
              >
                I agree to share my photo with our AI try-on service to generate my look.
              </label>
            </div>

            {/* Generation & Action Buttons */}
            {status === 'generating' ? (
              <button
                type="button"
                className="btn btn-outline"
                onClick={handleCancelGeneration}
                style={{ width: '100%', marginTop: '6px' }}
              >
                Cancel Generation
              </button>
            ) : resultData ? (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', marginTop: '6px' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleDownloadResult}
                  style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
                >
                  <Download size={14} /> Download Look
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={() => {
                    onSave()
                    notify('Try-on look saved to your collection')
                  }}
                  style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
                >
                  <Check size={14} /> Save Look
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleGenerateTryOn}
                disabled={!photoPreviewUrl || !consentGiven || availableModes.length === 0}
                style={{
                  width: '100%',
                  marginTop: '6px',
                  opacity: !photoPreviewUrl || !consentGiven || availableModes.length === 0 ? 0.6 : 1,
                  cursor: !photoPreviewUrl || !consentGiven || availableModes.length === 0 ? 'not-allowed' : 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                }}
              >
                <Sparkles size={14} />
                Generate Virtual Try-On
              </button>
            )}

            {/* Re-run button if result is already showing */}
            {resultData && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={handleGenerateTryOn}
                style={{ width: '100%', marginTop: '4px', fontSize: '0.75rem', color: 'var(--taupe)' }}
              >
                <RefreshCw size={12} style={{ marginRight: '4px' }} /> Re-generate Try-On
              </button>
            )}

            <p className="disclaimer" style={{ margin: '8px 0 0', fontSize: '0.68rem', color: 'var(--taupe)', textAlign: 'center' }}>
              {healthStatus.mockMode
                ? 'Simulated preview using isolated Leffa pipeline. No billable ZeroGPU calls are executed in this mode.'
                : 'See how this outfit looks on you. Results may take a moment.'}
            </p>
          </section>
        </div>
      </section>
    </div>
  )
}

