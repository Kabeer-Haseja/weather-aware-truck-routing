import type { Heatmap, HeatLayer } from "./api";
import { RISKS } from "./risk";

const MAX_SIZE = 360; // canvas pixels on the longer side
const SOLID = 0.6; // full colour within this many grid cells of a route...
const FADE = 1.3; // ...fading to nothing by here
const LUT_SIZE = 512;

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const inverseMercator = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

/**
 * Paints the forecast grid onto a small canvas that the map stretches over the corridor.
 *
 * The constructor works out once which grid nodes feed each pixel, so drawing a frame is only
 * a weighted sum and a colour lookup, which is fast enough to follow the slider.
 */
export class HeatmapCanvas {
  readonly canvas = document.createElement("canvas");
  /** Corners as [lon, lat]: top left, top right, bottom right, bottom left. */
  readonly corners: [[number, number], [number, number], [number, number], [number, number]];

  private readonly image: ImageData;
  private readonly context: CanvasRenderingContext2D;
  private readonly pixels: Uint32Array;
  private readonly alphas: Float32Array;
  private readonly nodes: Uint16Array; // four per pixel
  private readonly weights: Float32Array; // four per pixel
  private readonly values: Float32Array;

  constructor(
    private readonly heatmap: Heatmap,
    path: [lat: number, lon: number][],
  ) {
    const { spacing, south, west, rows, cols } = heatmap;
    const east = west + (cols - 1) * spacing;
    const north = south + (rows - 1) * spacing;
    this.corners = [[west, north], [east, north], [east, south], [west, south]];

    const top = mercator(north);
    const bottom = mercator(south);
    const spanX = ((east - west) * Math.PI) / 180;
    const pixelsPerUnit = MAX_SIZE / Math.max(spanX, top - bottom);
    const width = Math.max(2, Math.round(spanX * pixelsPerUnit));
    const height = Math.max(2, Math.round((top - bottom) * pixelsPerUnit));
    this.canvas.width = width;
    this.canvas.height = height;
    this.context = this.canvas.getContext("2d")!;
    this.image = this.context.createImageData(width, height);
    this.values = new Float32Array(heatmap.nodes.length);

    // Grid position of each canvas row and column.
    const gridX = Array.from({ length: width }, (_, x) => ((x + 0.5) / width) * (cols - 1));
    const gridY = Array.from(
      { length: height },
      (_, y) => (inverseMercator(top - ((y + 0.5) / height) * (top - bottom)) - south) / spacing,
    );
    const distances = distanceToPath(
      gridX,
      gridY,
      path.map(([lat, lon]) => [(lon - west) / spacing, (lat - south) / spacing]),
    );

    const nodeAt = new Map(heatmap.nodes.map(([row, col], i) => [row * cols + col, i]));
    const pixels: number[] = [];
    const alphas: number[] = [];
    const nodes: number[] = [];
    const weights: number[] = [];
    distances.forEach((distance, pixel) => {
      if (distance >= FADE) return;
      const x = gridX[pixel % width];
      const y = gridY[Math.floor(pixel / width)];
      const col = Math.min(Math.floor(x), cols - 2);
      const row = Math.min(Math.max(Math.floor(y), 0), rows - 2);
      const [dx, dy] = [x - col, y - row];
      const corners = [
        [nodeAt.get(row * cols + col), (1 - dx) * (1 - dy)],
        [nodeAt.get(row * cols + col + 1), dx * (1 - dy)],
        [nodeAt.get((row + 1) * cols + col), (1 - dx) * dy],
        [nodeAt.get((row + 1) * cols + col + 1), dx * dy],
      ];
      // Some corners at the corridor's edge have no forecast; the others share their weight.
      const total = corners.reduce((sum, [node, weight]) => sum + (node === undefined ? 0 : weight!), 0);
      if (total < 0.01) return;
      pixels.push(pixel);
      alphas.push(Math.min(1, (FADE - distance) / (FADE - SOLID)));
      for (const [node, weight] of corners) {
        nodes.push(node ?? 0);
        weights.push(node === undefined ? 0 : weight! / total);
      }
    });
    this.pixels = Uint32Array.from(pixels);
    this.alphas = Float32Array.from(alphas);
    this.nodes = Uint16Array.from(nodes);
    this.weights = Float32Array.from(weights);
  }

  /** `hour` may be fractional; neighbouring hours are blended. */
  draw(layer: HeatLayer, hour: number) {
    const frames = this.heatmap.layers[layer];
    const index = Math.min(Math.floor(hour), frames.length - 2);
    const [before, after, t] = [frames[index], frames[index + 1], hour - index];
    const toLut = (LUT_SIZE - 1) / (4 * this.heatmap.scale);
    const { values, nodes, weights, pixels, alphas } = this;
    for (let i = 0; i < values.length; i++) {
      values[i] = (before[i] + (after[i] - before[i]) * t) * toLut;
    }

    const data = this.image.data;
    for (let i = 0, n = 0; i < pixels.length; i++, n += 4) {
      const value =
        values[nodes[n]] * weights[n] +
        values[nodes[n + 1]] * weights[n + 1] +
        values[nodes[n + 2]] * weights[n + 2] +
        values[nodes[n + 3]] * weights[n + 3];
      const color = Math.min(LUT_SIZE - 1, Math.round(value)) * 4;
      const out = pixels[i] * 4;
      data[out] = LUT[color];
      data[out + 1] = LUT[color + 1];
      data[out + 2] = LUT[color + 2];
      data[out + 3] = LUT[color + 3] * alphas[i];
    }
    this.context.putImageData(this.image, 0, 0);
  }
}

/** Distance from every pixel to the nearest path point, in grid cells (Infinity when far). */
function distanceToPath(gridX: number[], gridY: number[], path: [x: number, y: number][]) {
  const width = gridX.length;
  const distances = new Float32Array(width * gridY.length).fill(Infinity);
  for (const [px, py] of path) {
    const firstX = gridX.findIndex((x) => x > px - FADE);
    const firstY = gridY.findIndex((y) => y < py + FADE);
    for (let y = firstY; y >= 0 && y < gridY.length && gridY[y] > py - FADE; y++) {
      for (let x = firstX; x >= 0 && x < width && gridX[x] < px + FADE; x++) {
        const distance = Math.hypot(gridX[x] - px, gridY[y] - py);
        if (distance < distances[y * width + x]) distances[y * width + x] = distance;
      }
    }
  }
  return distances;
}

/** RGBA for scores 0 to 4. Each level keeps its legend colour, blending just before the next. */
const LUT = (() => {
  const lut = new Uint8ClampedArray(LUT_SIZE * 4);
  const rgb = RISKS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)));
  for (let i = 0; i < LUT_SIZE; i++) {
    const score = (i / (LUT_SIZE - 1)) * 4;
    const level = Math.min(Math.floor(score), 3);
    const blend = Math.max(0, (score - level - 0.7) / 0.3);
    for (let c = 0; c < 3; c++) lut[i * 4 + c] = rgb[level][c] + (rgb[level + 1][c] - rgb[level][c]) * blend;
    // Calm areas stay faint so worse weather stands out.
    lut[i * 4 + 3] = 255 * (0.12 + 0.53 * Math.min(1, score));
  }
  return lut;
})();
