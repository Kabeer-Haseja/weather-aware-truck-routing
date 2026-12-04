import type { Route } from "./api";

/** Returns a function giving the truck's [lon, lat] on a route at a moment in time. */
export function truckTracker(route: Route): (time: number) => [number, number] {
  const line = route.segments.flatMap((segment) => segment.line);
  const along = [0];
  for (let i = 1; i < line.length; i++) {
    const [[lonA, latA], [lonB, latB]] = [line[i - 1], line[i]];
    const shrink = Math.cos((latA * Math.PI) / 180);
    along.push(along[i - 1] + Math.hypot((lonB - lonA) * shrink, latB - latA));
  }
  const times = route.checkpoints.map((checkpoint) => Date.parse(checkpoint.eta));
  const miles = route.checkpoints.map((checkpoint) => checkpoint.mile);

  return (time) => {
    const mile = interpolate(times, miles, time);
    const distance = (mile / route.miles) * along[along.length - 1];
    return [
      interpolate(along, line.map((point) => point[0]), distance),
      interpolate(along, line.map((point) => point[1]), distance),
    ];
  };
}

function interpolate(xs: number[], ys: number[], x: number) {
  const i = xs.findIndex((value) => value >= x);
  if (i === 0) return ys[0];
  if (i < 0) return ys[ys.length - 1];
  return ys[i - 1] + ((ys[i] - ys[i - 1]) * (x - xs[i - 1])) / (xs[i] - xs[i - 1]);
}
