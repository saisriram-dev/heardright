export type Theme = 'sea' | 'studio' | 'dark' | 'exam' | 'field' | 'night'
export interface WorldPhotos { field: string; night: string; pageLeft: string; pageRight: string }
export interface World { ready: Promise<unknown>; onTheme: ((name: Theme) => void) | null; keep: boolean; setProgress(v: number): void; jump(v: number): void; speak(v: number): void; dispose(): void }
export const CHAPTERS: number[]
export function createWorld(canvas: HTMLCanvasElement, photos: WorldPhotos): World
