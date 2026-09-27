import type { UploadSignature } from './types'

// A different host than our own backend, a different body shape (multipart form
// data, not JSON), and deliberately no `credentials: 'include'` - our own auth
// cookie has no business going to Cloudinary, only to our own API - this
// genuinely isn't the same kind of request api/client.ts's `api()` wrapper is
// built for, so it gets its own small client here rather than being forced
// through that one. Mirrors how the backend keeps its own external-API client
// (Open Library) in app/services/, separate from its own route handlers.

export class CloudinaryUploadError extends Error {}

/**
 * Upload one file straight from the browser to Cloudinary, using a signature our
 * backend already generated (POST /uploads/signature - see api/hooks.ts's
 * useAddHighlight, which calls this as the middle step of a three-step mutation).
 * The file never passes through our own server.
 */
export async function uploadToCloudinary(file: File, sig: UploadSignature): Promise<string> {
  const form = new FormData()
  form.append('file', file)
  form.append('api_key', sig.api_key)
  form.append('timestamp', String(sig.timestamp))
  form.append('signature', sig.signature)
  form.append('folder', sig.folder)

  let response: Response
  try {
    response = await fetch(`https://api.cloudinary.com/v1_1/${sig.cloud_name}/image/upload`, {
      method: 'POST',
      body: form,
    })
  } catch {
    throw new CloudinaryUploadError("Couldn't reach the image upload service. Check your connection and try again.")
  }

  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    // Cloudinary's error body is {"error": {"message": "..."}}.
    const message = (data as { error?: { message?: string } } | null)?.error?.message
    throw new CloudinaryUploadError(message || `Upload failed (${response.status}). Try again in a moment.`)
  }

  const secureUrl = (data as { secure_url?: string } | null)?.secure_url
  if (!secureUrl) {
    throw new CloudinaryUploadError('Upload succeeded, but no image URL came back. Try again.')
  }
  return secureUrl
}
