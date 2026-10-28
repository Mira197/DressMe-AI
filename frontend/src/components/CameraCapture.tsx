import { useEffect, useRef, useState } from "react"
import { Camera } from "lucide-react"
import { Button, Modal } from "./shared"

type CameraCaptureProps = {
  onCapture: (file: File) => void
  onClose: () => void
  onError: (message: string) => void
}

function cameraErrorMessage(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError") return "Camera permission denied."
    if (error.name === "NotFoundError") return "No camera found."
    if (error.name === "NotReadableError") return "Camera is already in use."
  }
  return "Unable to access camera."
}

export default function CameraCapture({
  onCapture,
  onClose,
  onError,
}: CameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const [stream, setStream] = useState<MediaStream | null>(null)

  useEffect(() => {
    let active = true
    let currentStream: MediaStream | null = null

    const startCamera = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        onError("Unable to access camera.")
        return
      }

      try {
        const nextStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user" },
          audio: false,
        })
        if (!active) {
          nextStream.getTracks().forEach((track) => track.stop())
          return
        }
        currentStream = nextStream
        setStream(nextStream)
        if (videoRef.current) videoRef.current.srcObject = nextStream
      } catch (error) {
        onError(cameraErrorMessage(error))
        onClose()
      }
    }

    void startCamera()

    return () => {
      active = false
      currentStream?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  useEffect(() => {
    if (videoRef.current && stream) {
      videoRef.current.srcObject = stream
    }
  }, [stream])

  const stopCamera = () => {
    stream?.getTracks().forEach((track) => track.stop())
    setStream(null)
  }

  const closeCamera = () => {
    stopCamera()
    onClose()
  }

  const capture = () => {
    const video = videoRef.current
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      onError("Camera preview is not ready.")
      return
    }

    const canvas = document.createElement("canvas")
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const context = canvas.getContext("2d")
    if (!context) {
      onError("Unable to capture camera image.")
      return
    }

    context.drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          onError("Unable to capture camera image.")
          return
        }
        const file = new File([blob], "bo3-camera-capture.jpg", {
          type: "image/jpeg",
        })
        stopCamera()
        onCapture(file)
        onClose()
      },
      "image/jpeg",
      0.92,
    )
  }

  return (
    <Modal title="Use your camera" onClose={closeCamera} wide>
      <div>
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          aria-label="Camera preview"
          style={{
            display: "block",
            width: "100%",
            maxHeight: "60vh",
            borderRadius: "14px",
            background: "var(--wine)",
            objectFit: "cover",
          }}
        />
        <div className="modal-actions" style={{ marginTop: "14px" }}>
          <Button variant="outline" onClick={closeCamera}>
            Cancel
          </Button>
          <Button onClick={capture} disabled={!stream}>
            <Camera /> Capture
          </Button>
        </div>
      </div>
    </Modal>
  )
}
