export interface BookScene { setProgress(v:number):void; jump(v:number):void; speak(v:number):void; flip():void; dispose():void }
export function createBookScene(canvas: HTMLCanvasElement): BookScene;
