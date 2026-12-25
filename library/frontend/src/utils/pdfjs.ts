import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import type { PDFDocumentLoadingTask } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

GlobalWorkerOptions.workerSrc = pdfWorker

const pdfjsAssetBase = `${import.meta.env.BASE_URL}pdfjs/`

export const pdfDocumentOptions = {
  cMapUrl: `${pdfjsAssetBase}cmaps/`,
  cMapPacked: true,
  standardFontDataUrl: `${pdfjsAssetBase}standard_fonts/`,
  wasmUrl: `${pdfjsAssetBase}wasm/`,
  iccUrl: `${pdfjsAssetBase}iccs/`,
  useSystemFonts: true,
} as const

export function openPdfDocument(
  src: string,
  extra: {
    withCredentials?: boolean
    disableRange?: boolean
  } = {}
): PDFDocumentLoadingTask {
  return getDocument({
    url: src,
    withCredentials: extra.withCredentials ?? false,
    disableRange: extra.disableRange ?? true,
    ...pdfDocumentOptions,
  })
}
