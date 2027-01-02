// What the person chose, kept for /run/:id and for "Try again". It never leaves this browser tab.
import type { NewRun } from './api'

const LONGEST_SIDE = 1400

export interface MyPage extends Omit<NewRun, 'file'> {
  file_name: string
  /** Gone after a refresh, because a browser cannot keep a chosen file */
  file?: File
  /** A small copy as a data: address. Only for PNG and JPG. */
  picture?: string
}

const inMemory = new Map<string, MyPage>()
const detailsKey = (id: string) => `heardright-run-${id}`
const PICTURE_KEY = 'heardright-picture' // only the newest picture is kept: there is room for about 5 MB

export const isPdf = (file: File) => file.type === 'application/pdf' || /\.pdf$/i.test(file.name)

/** Undefined when there is nothing to show: a PDF, or a picture this browser cannot open. */
export async function smallCopy(file: File): Promise<string | undefined> {
  if (isPdf(file)) return undefined
  try {
    const picture = await createImageBitmap(file)
    const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(picture.width * scale))
    canvas.height = Math.max(1, Math.round(picture.height * scale))
    const pen = canvas.getContext('2d')
    if (!pen) return undefined
    pen.fillStyle = 'white' // a see-through PNG would turn black as a JPG
    pen.fillRect(0, 0, canvas.width, canvas.height)
    pen.drawImage(picture, 0, 0, canvas.width, canvas.height)
    picture.close()
    return canvas.toDataURL('image/jpeg', 0.8)
  } catch {
    return undefined
  }
}

export function remember(runId: string, page: MyPage) {
  inMemory.clear() // one page at a time, so old files do not fill the memory
  inMemory.set(runId, page)
  const { file: _file, picture, ...details } = page
  try {
    sessionStorage.removeItem(PICTURE_KEY)
    sessionStorage.setItem(detailsKey(runId), JSON.stringify(details))
    if (picture) sessionStorage.setItem(PICTURE_KEY, JSON.stringify({ runId, picture }))
  } catch {
    // No room, or storage is switched off. The run still works, a refresh just has less to show.
  }
}

export function recall(runId: string): MyPage | null {
  const kept = inMemory.get(runId)
  if (kept) return kept
  try {
    const details = sessionStorage.getItem(detailsKey(runId))
    if (!details) return null
    const newest = JSON.parse(sessionStorage.getItem(PICTURE_KEY) ?? 'null')
    return { ...JSON.parse(details), picture: newest?.runId === runId ? newest.picture : undefined }
  } catch {
    return null
  }
}
