import React, { useEffect, useRef, useState } from 'react'
import { AlertCircle, Camera, X } from 'lucide-react'

export default function CameraCapture({ onCapture, onClose }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    const startCamera = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('Live camera is unavailable in this browser. Use the photo upload option instead.')
        return
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: { ideal: 'environment' } },
        })
        if (!active) {
          stream.getTracks().forEach(track => track.stop())
          return
        }
        streamRef.current = stream
        videoRef.current.srcObject = stream
        await videoRef.current.play()
        if (active) setReady(true)
      } catch (cameraError) {
        if (active) {
          setError(cameraError.name === 'NotAllowedError'
            ? 'Camera permission was denied. Allow camera access in your browser settings, or upload a photo.'
            : cameraError.name === 'NotFoundError'
              ? 'No camera was found. Use the photo upload option instead.'
              : 'Could not start the camera. Use the photo upload option instead.')
        }
      }
    }

    startCamera()
    return () => {
      active = false
      streamRef.current?.getTracks().forEach(track => track.stop())
      streamRef.current = null
    }
  }, [])

  const capture = () => {
    const video = videoRef.current
    if (!video?.videoWidth || !video.videoHeight) {
      setError('The camera is not ready yet. Please wait and try again.')
      return
    }
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const context = canvas.getContext('2d')
    if (!context) {
      setError('Could not prepare the camera image. Please try again.')
      return
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(blob => {
      if (!blob) {
        setError('Could not capture the camera image. Please try again.')
        return
      }
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-')
      onCapture(new File([blob], `camera-${timestamp}.jpg`, { type: 'image/jpeg' }))
      onClose()
    }, 'image/jpeg', 0.92)
  }

  return <div className="live-camera">
    <video ref={videoRef} className="live-camera-preview" autoPlay playsInline muted aria-label="Live camera preview" />
    {!ready && !error && <span className="form-help">Starting camera...</span>}
    {error && <div className="error-box" role="alert"><AlertCircle size={16} />{error}</div>}
    <div className="live-camera-actions">
      <button type="button" className="primary-button" disabled={!ready} onClick={capture}><Camera size={16} /> Capture photo</button>
      <button type="button" className="secondary-button" onClick={onClose}><X size={16} /> Close camera</button>
    </div>
  </div>
}
